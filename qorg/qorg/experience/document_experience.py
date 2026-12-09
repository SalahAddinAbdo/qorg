"""Permission-safe document summaries, attention flags and related evidence."""
from __future__ import annotations

import frappe
from frappe import _

from qorg.qorg.experience.generic_journeys import get_document_journey_payload
from qorg.qorg.experience.journey_metrics import get_document_metrics
from qorg.qorg.experience.widget_registry import resolve_widgets, decorate

SUMMARY_DEFINITIONS = {
    "Project": (("status", "Status"), ("percent_complete", "Completion"), ("expected_start_date", "Start"), ("expected_end_date", "End"), ("company", "Company")),
    "Material Request": (("material_request_type", "Request Type"), ("transaction_date", "Date"), ("schedule_date", "Required By"), ("status", "Status"), ("company", "Company")),
    "Purchase Order": (("supplier", "Supplier"), ("grand_total", "Total"), ("per_received", "Received"), ("per_billed", "Billed"), ("schedule_date", "Required By")),
    "Purchase Receipt": (("supplier", "Supplier"), ("posting_date", "Posting Date"), ("grand_total", "Total"), ("status", "Status"), ("is_return", "Return")),
    "Purchase Invoice": (("supplier", "Supplier"), ("grand_total", "Total"), ("outstanding_amount", "Outstanding"), ("due_date", "Due Date"), ("status", "Status")),
    "Sales Order": (("customer", "Customer"), ("grand_total", "Total"), ("per_delivered", "Delivered"), ("per_billed", "Billed"), ("delivery_date", "Delivery Date")),
    "Delivery Note": (("customer", "Customer"), ("posting_date", "Posting Date"), ("grand_total", "Total"), ("status", "Status"), ("is_return", "Return")),
    "Sales Invoice": (("customer", "Customer"), ("grand_total", "Total"), ("outstanding_amount", "Outstanding"), ("due_date", "Due Date"), ("status", "Status")),
    "Payment Entry": (("payment_type", "Payment Type"), ("party", "Party"), ("paid_amount", "Paid"), ("received_amount", "Received"), ("unallocated_amount", "Unallocated")),
    "Asset": (("asset_name", "Asset"), ("status", "Status"), ("location", "Location"), ("custodian", "Custodian"), ("gross_purchase_amount", "Purchase Value")),
    "Asset Custody": (("asset", "Asset"), ("custody_status", "Status"), ("custodian", "Custodian"), ("expected_return_date", "Expected Return"), ("condition_at_return", "Return Condition")),
    "Asset Incident": (("asset", "Asset"), ("incident_type", "Incident Type"), ("incident_status", "Status"), ("estimated_loss", "Estimated Loss"), ("decision", "Decision")),
    "Vehicle Request": (("status", "Status"), ("required_date", "Required Date"), ("vehicle", "Vehicle"), ("driver", "Driver"), ("project", "Project")),
    "Vehicle Trip": (("trip_status", "Status"), ("vehicle", "Vehicle"), ("driver", "Driver"), ("planned_return", "Planned Return"), ("distance", "Distance")),
    "Vehicle Inspection": (("inspection_type", "Inspection Type"), ("result", "Result"), ("vehicle", "Vehicle"), ("inspection_date", "Date"), ("odometer", "Odometer")),
    "Travel Fund": (("settlement_method", "Settlement Method"), ("payment_responsibility", "Responsibility"), ("amount", "Amount"), ("project", "Project"), ("funding_agreement", "Funding Agreement")),
    "Travel Report": (("settlement_status", "Settlement"), ("approved_amount", "Approved"), ("advance_amount", "Advance"), ("payable_amount", "Payable"), ("recoverable_amount", "Recoverable")),
    "Training Need Request": (("status", "Status"), ("requested_for_employee", "Employee"), ("request_date", "Request Date"), ("training_event", "Training Event")),
    "Training Assessment": (("status", "Status"), ("employee", "Employee"), ("assessment_type", "Assessment Type"), ("passed", "Passed"), ("assessment_date", "Date")),
    "Training Follow-up": (("status", "Status"), ("employee", "Employee"), ("due_date", "Due Date"), ("application_level", "Application"), ("performance_improvement", "Improvement")),
    "Evaluation Assignment": (("status", "Status"), ("employee", "Employee"), ("evaluation_type", "Evaluation Type"), ("from_date", "From"), ("to_date", "To")),
    "Service Allowance Accrual": (("operational_status", "Status"), ("payment_status", "Payment"), ("accrual_type", "Accrual Type"), ("total_net_payable", "Net Payable"), ("journal_entry", "Journal Entry")),
    "Service and Allowance Accrual": (("operational_status", "Status"), ("payment_status", "Payment"), ("accrual_type", "Accrual Type"), ("total_net_payable", "Net Payable"), ("journal_entry", "Journal Entry")),
}

CURRENCY_TYPES = {"Currency"}
PERCENT_TYPES = {"Percent"}


def _summary(doc):
    definition = SUMMARY_DEFINITIONS.get(doc.doctype, ())
    items = []
    for fieldname, label in definition:
        field = doc.meta.get_field(fieldname)
        if not field:
            continue
        value = doc.get(fieldname)
        if value in (None, ""):
            continue
        items.append({
            "fieldname": fieldname,
            "label": label,
            "value": value,
            "fieldtype": field.fieldtype,
            "options": field.options,
        })
    return items[:6]


def _attention(doc, journeys, metrics):
    flags = []
    for journey in journeys:
        for stage in journey.get("stages") or []:
            if stage.get("state") in {"blocked", "partial", "returned"}:
                flags.append({"severity": "warning" if stage.get("state") == "partial" else "danger", "label": stage.get("label"), "state": stage.get("state"), "journey": journey.get("key")})
    if metrics.get("is_overdue"):
        flags.append({"severity": "danger", "label": "Overdue", "state": "blocked"})
    if doc.meta.has_field("workflow_state") and doc.get("workflow_state") in {"Rejected", "On Hold"}:
        flags.append({"severity": "danger", "label": doc.workflow_state, "state": "blocked"})
    seen = set(); result = []
    for flag in flags:
        identity = (flag.get("label"), flag.get("state"), flag.get("journey"))
        if identity not in seen:
            seen.add(identity); result.append(flag)
    return result[:8]


def _related(journeys):
    related = []; seen = set()
    for journey in journeys:
        for stage in journey.get("stages") or []:
            for item in stage.get("evidence") or []:
                identity = (item.get("doctype"), item.get("name"))
                if all(identity) and identity not in seen:
                    seen.add(identity)
                    related.append({**item, "label": stage.get("label"), "journey": journey.get("key")})
    return related[:20]


def get_document_experience_payload(doctype, name):
    if not doctype or not name or not frappe.db.exists(doctype, name):
        frappe.throw(_("Document {0} {1} does not exist.").format(doctype or "", name or ""), frappe.DoesNotExistError)
    if not frappe.has_permission(doctype, "read", name):
        frappe.throw(_("You are not permitted to read {0} {1}.").format(doctype, name), frappe.PermissionError)
    doc = frappe.get_doc(doctype, name)
    journey_payload = get_document_journey_payload(doctype, name)
    metrics = get_document_metrics(doctype, name)
    return {
        "contract_version": "document-experience-v1",
        "doctype": doctype,
        "name": name,
        "summary": _summary(doc),
        "attention": _attention(doc, journey_payload.get("journeys") or [], metrics),
        "related": _related(journey_payload.get("journeys") or []),
        "metrics": metrics,
        "widget_registry": {"contract_version": "widget-contract-v1", "widgets": resolve_widgets(surface="form", user=frappe.session.user)},
        "widget_states": {"document_summary": decorate("document_summary", _summary(doc)), "journey_rail": decorate("journey_rail", journey_payload.get("journeys") or [])},
    }


@frappe.whitelist()
def get_document_experience(doctype, name):
    return get_document_experience_payload(doctype, name)
