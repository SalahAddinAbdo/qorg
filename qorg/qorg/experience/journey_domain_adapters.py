"""Explicit, permission-filtered evidence adapters for governed journeys.

Each adapter uses known Frappe/ERPNext/QOrg reference fields. Missing DocTypes or
fields are skipped. All enumeration uses frappe.get_list so user permissions and
user-permission constraints remain active.
"""
from __future__ import annotations

from collections import defaultdict
import frappe

from qorg.qorg.experience.journey_metrics import get_document_metrics, completion_from_metrics

LIMIT = 20

# target stage key -> (parent doctype, child doctype, child reference field)
CHILD_REFERENCE_ADAPTERS = {
    "procure_to_pay": {
        "order": (("Purchase Order", "Purchase Order Item", "material_request"),),
        "receipt": (("Purchase Receipt", "Purchase Receipt Item", "purchase_order"),),
        "invoice": (
            ("Purchase Invoice", "Purchase Invoice Item", "purchase_order"),
            ("Purchase Invoice", "Purchase Invoice Item", "purchase_receipt"),
        ),
        "payment": (("Payment Entry", "Payment Entry Reference", "reference_name"),),
    },
    "order_to_cash": {
        "order": (("Sales Order", "Sales Order Item", "prevdoc_docname"),),
        "delivery": (("Delivery Note", "Delivery Note Item", "against_sales_order"),),
        "invoice": (
            ("Sales Invoice", "Sales Invoice Item", "sales_order"),
            ("Sales Invoice", "Sales Invoice Item", "delivery_note"),
        ),
        "payment": (("Payment Entry", "Payment Entry Reference", "reference_name"),),
    },
}

# Parent document child table evidence. The child row itself is evidence for the stage.
PARENT_CHILD_ADAPTERS = {
    "travel_and_settlement": {"fund": (("Travel Request", "Travel Fund", "qorg_funding"),)},
    "grant_lifecycle": {"installment": (("Funding Agreement", "Funding Installment", "installments"),)},
    "fleet_lifecycle": {
        "fuel": (("Vehicle Trip", "Trip Fuel", "fuel_entries"),),
        "incident": (("Vehicle Trip", "Trip Incident", "incidents"),),
    },
}


def _exists(doctype):
    return bool(doctype and frappe.db.exists("DocType", doctype))


def _readable(doctype, name=None):
    return bool(_exists(doctype) and frappe.has_permission(doctype, "read", name))


def _safe_fields(doctype):
    meta = frappe.get_meta(doctype)
    fields = ["name", "docstatus", "modified"]
    for fieldname in ("workflow_state", "status", meta.title_field):
        if fieldname and meta.has_field(fieldname):
            fields.append(fieldname)
    return list(dict.fromkeys(fields))


def _row_state(row):
    if int(row.get("docstatus") or 0) == 2:
        return "cancelled"
    status = str(row.get("workflow_state") or row.get("status") or "").strip().lower()
    if status in {"blocked", "rejected", "on hold", "failed"}:
        return "blocked"
    if status in {"completed", "closed", "approved", "paid", "settled", "submitted", "finished", "accepted"} or int(row.get("docstatus") or 0) == 1:
        return "completed"
    return "active"


def _parent_names_from_child(parent_doctype, child_doctype, reference_field, source_name):
    if not (_exists(parent_doctype) and _exists(child_doctype)):
        return []
    child_meta = frappe.get_meta(child_doctype)
    if not child_meta.has_field(reference_field):
        return []
    if not _readable(parent_doctype):
        return []
    # Child tables have no independent Read permission in Frappe 16.
    # Query candidate parent IDs only; check parent permissions before returning.
    rows = frappe.get_all(
        child_doctype,
        filters={reference_field: source_name, "parenttype": parent_doctype},
        pluck="parent", distinct=True, limit_page_length=LIMIT * 5,
    )
    return list(dict.fromkeys(name for name in rows if name and _readable(parent_doctype, name)))[:LIMIT]


def _parent_evidence(parent_doctype, names):
    result = []
    for name in names[:LIMIT]:
        if not _readable(parent_doctype, name):
            continue
        row = frappe.db.get_value(parent_doctype, name, _safe_fields(parent_doctype), as_dict=True)
        if row:
            metrics = get_document_metrics(parent_doctype, name)
            result.append({"doctype": parent_doctype, "name": name, "state": completion_from_metrics(parent_doctype, metrics) or _row_state(row), "modified": row.get("modified"), "source": "child_reference", "metrics": metrics})
    return result


def _payment_reference_evidence(source_doctype, source_name):
    if not (_exists("Payment Entry") and _exists("Payment Entry Reference")):
        return []
    meta = frappe.get_meta("Payment Entry Reference")
    required = {"reference_doctype", "reference_name"}
    if not all(meta.has_field(fieldname) for fieldname in required):
        return []
    if not _readable("Payment Entry"):
        return []
    rows = frappe.get_all(
        "Payment Entry Reference",
        filters={"reference_doctype": source_doctype, "reference_name": source_name, "parenttype": "Payment Entry"},
        pluck="parent", distinct=True, limit_page_length=LIMIT * 5,
    )
    names = list(dict.fromkeys(name for name in rows if name and _readable("Payment Entry", name)))[:LIMIT]
    return _parent_evidence("Payment Entry", names)


def _fleet_child_evidence(doc, child_doctype, table_field):
    if not doc.meta.has_field(table_field):
        return []
    rows = doc.get(table_field) or []
    result = []
    for row in rows[:LIMIT]:
        state = "cancelled" if doc.docstatus == 2 else "completed" if doc.docstatus == 1 else "active"
        if child_doctype == "Funding Installment" and doc.docstatus != 2:
            state = {"Received":"completed", "Partially Received":"partial", "Overdue":"blocked",
                     "Cancelled":"cancelled"}.get(row.get("status"), "active")
        result.append({
            "doctype": child_doctype,
            "name": row.name,
            "route_doctype": doc.doctype,
            "route_name": doc.name,
            "docstatus": int(doc.docstatus),
            "state": state,
            "modified": doc.modified,
            "source": "parent_child_table",
        })
    return result


def resolve_domain_evidence(journey_key, doc, stages):
    evidence = defaultdict(list)
    for stage_key, adapters in CHILD_REFERENCE_ADAPTERS.get(journey_key, {}).items():
        for parent_doctype, child_doctype, reference_field in adapters:
            if child_doctype == "Payment Entry Reference":
                rows = _payment_reference_evidence(doc.doctype, doc.name)
            else:
                names = _parent_names_from_child(parent_doctype, child_doctype, reference_field, doc.name)
                rows = _parent_evidence(parent_doctype, names)
            evidence[stage_key].extend(rows)
    for stage_key, adapters in PARENT_CHILD_ADAPTERS.get(journey_key, {}).items():
        for _parent_doctype, child_doctype, table_field in adapters:
            if doc.doctype == _parent_doctype and any(stage["key"] == stage_key for stage in stages):
                evidence[stage_key].extend(_fleet_child_evidence(doc, child_doctype, table_field))
    # Deduplicate and cap each stage.
    for stage_key, rows in list(evidence.items()):
        unique = []
        seen = set()
        for row in rows:
            identity = (row.get("doctype"), row.get("name"))
            if identity in seen:
                continue
            seen.add(identity)
            unique.append(row)
        evidence[stage_key] = unique[:LIMIT]
    return dict(evidence)
