"""Permission-aware graph builder for Project document cycles."""
from __future__ import annotations

from collections import defaultdict
import frappe
from frappe.utils import cint, flt

from .permissions import can_read_doctype, can_read_document
from .registry import CHILD_RELATIONS, PAYMENT_REFERENCE, PROCUREMENT_NODE_SPECS, PROCUREMENT_STAGES
from .status import completion_metrics, is_overdue, normalize_status

DISPLAY_CANDIDATES = (
    "title", "subject", "status", "workflow_state", "docstatus", "company", "supplier",
    "currency", "grand_total", "base_grand_total", "rounded_total", "outstanding_amount",
    "transaction_date", "posting_date", "schedule_date", "due_date", "valid_till",
    "per_received", "per_billed", "per_paid", "modified", "creation",
)
# These registered QOrg models have an explicit operational status under
# a domain-specific fieldname rather than a generic status field.
STATUS_FIELDS = {
    "Asset Custody": "custody_status",
    "Asset Incident": "incident_status",
    "Commitment Ledger": "lifecycle_status",
    "Indicator Result Entry": "data_quality_status",
    "Physical Verification": "approval_status",
    "Procurement Submission": "submission_status",
    "Stock Handover": "handover_status",
}
ITEM_PROJECT_PARENTS = (
    ("Material Request", "Material Request Item"), ("Request for Quotation", "Request for Quotation Item"),
    ("Supplier Quotation", "Supplier Quotation Item"), ("Purchase Order", "Purchase Order Item"),
    ("Purchase Receipt", "Purchase Receipt Item"), ("Purchase Invoice", "Purchase Invoice Item"),
)


def _meta_fields(doctype):
    meta = frappe.get_meta(doctype)
    return {"name", "docstatus", "creation", "modified"} | {f.fieldname for f in meta.fields}


def _valid_fields(doctype, candidates):
    present = _meta_fields(doctype)
    return [field for field in candidates if field in present]


def _get_rows(doctype, filters, fields, limit=5000):
    if not can_read_doctype(doctype):
        return []
    return frappe.get_list(
        doctype, filters=filters, fields=_valid_fields(doctype, fields),
        order_by="modified desc", limit_page_length=limit,
    )


def _seed_names(project):
    names = defaultdict(set)
    for spec in PROCUREMENT_NODE_SPECS:
        doctype = spec["doctype"]
        if not can_read_doctype(doctype):
            continue
        for field in spec.get("project_fields", ()):
            if field in _meta_fields(doctype):
                for name in frappe.get_list(doctype, filters={field: project}, pluck="name", limit_page_length=5000):
                    names[doctype].add(name)
    for parent, child in ITEM_PROJECT_PARENTS:
        if not (can_read_doctype(parent) and frappe.db.exists("DocType", child)):
            continue
        fields = _meta_fields(child)
        if "project" not in fields:
            continue
        # Child DocTypes do not have independent read permissions in Frappe v16.
        # Read child rows without permission expansion, then authorize every parent.
        for name in frappe.get_all(child, filters={"project": project}, pluck="parent", limit_page_length=10000):
            if name and can_read_document(parent, name):
                names[parent].add(name)
    return names


def _status_context(doctype):
    meta = frappe.get_meta(doctype)
    field = frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1}, "workflow_state_field")
    if not isinstance(field, str) or field not in {f.fieldname for f in meta.fields}:
        field = None
    return bool(cint(getattr(meta, "is_submittable", 1))), field


def _node(spec, row, submittable=True, workflow_field=None):
    doctype = spec["doctype"]
    status_field = STATUS_FIELDS.get(doctype, "status")
    operational_status = row.get(status_field) or row.get("status")
    state_row = dict(row, status=operational_status, doctype=doctype)
    workflow_state = row.get(workflow_field) if workflow_field else None
    date = None
    for field in spec.get("date_fields", ()):
        if row.get(field):
            date = row.get(field)
            break
    amount = row.get("grand_total")
    if amount is None:
        amount = row.get("rounded_total")
    return {
        "id": f'{spec["doctype"]}::{row.name}', "doctype": spec["doctype"], "name": row.name,
        "stage": spec["stage"], "title": row.get("title") or row.get("subject") or row.name,
        "status": operational_status, "workflow_state": workflow_state,
        "docstatus": cint(row.get("docstatus")), "normalized_status": normalize_status(state_row, submittable=submittable, active_workflow_state=workflow_state),
        "overdue": is_overdue(state_row, submittable=submittable, active_workflow_state=workflow_state), "date": date, "supplier": row.get("supplier"),
        "company": row.get("company"), "currency": row.get("currency"), "amount": flt(amount) if amount is not None else None,
        "metrics": completion_metrics(row), "modified": row.get("modified"),
    }


def _add_edge(edges, source_doctype, source_name, target_doctype, target_name, relation):
    if not all((source_doctype, source_name, target_doctype, target_name)):
        return
    key = (source_doctype, source_name, target_doctype, target_name, relation)
    edges[key] = {
        "source": f"{source_doctype}::{source_name}", "target": f"{target_doctype}::{target_name}",
        "relation": relation,
    }


def _expand_direct(names, edges):
    changed = False
    specs = {spec["doctype"]: spec for spec in PROCUREMENT_NODE_SPECS}
    for doctype, current in list(names.items()):
        spec = specs.get(doctype)
        if not spec or not current or not can_read_doctype(doctype):
            continue
        fields = ["name"] + [field for field, _ in spec.get("links", ())]
        for row in _get_rows(doctype, {"name": ["in", list(current)]}, fields):
            for field, source_doctype in spec.get("links", ()):
                source_name = row.get(field)
                if source_name and source_name not in names[source_doctype] and can_read_document(source_doctype, source_name):
                    names[source_doctype].add(source_name); changed = True
                if source_name:
                    _add_edge(edges, source_doctype, source_name, doctype, row.name, field)
        # Find downstream documents that point to any current document.
        for target in PROCUREMENT_NODE_SPECS:
            target_dt = target["doctype"]
            if not can_read_doctype(target_dt):
                continue
            for field, source_dt in target.get("links", ()):
                if source_dt != doctype or field not in _meta_fields(target_dt):
                    continue
                for row in _get_rows(target_dt, {field: ["in", list(current)]}, ["name", field]):
                    if row.name not in names[target_dt]: names[target_dt].add(row.name); changed = True
                    _add_edge(edges, doctype, row.get(field), target_dt, row.name, field)
    return changed


def _expand_children(names, edges):
    changed = False
    for target_parent, child, link_field, source_dt, relation in CHILD_RELATIONS:
        if not (can_read_doctype(target_parent) and source_dt in names and names[source_dt] and frappe.db.exists("DocType", child)):
            continue
        child_fields = _meta_fields(child)
        if link_field not in child_fields:
            continue
        rows = frappe.get_all(
            child, filters={link_field: ["in", list(names[source_dt])]}, fields=["parent", link_field],
            limit_page_length=10000,
        )
        for row in rows:
            if not can_read_document(target_parent, row.parent):
                continue
            if row.parent not in names[target_parent]: names[target_parent].add(row.parent); changed = True
            _add_edge(edges, source_dt, row.get(link_field), target_parent, row.parent, relation)
    return changed


def _expand_payments(names, edges):
    changed = False
    payment_dt, reference_child, type_field, name_field = PAYMENT_REFERENCE
    if not can_read_doctype(payment_dt) or not frappe.db.exists("DocType", reference_child):
        return False
    for source_dt in ("Purchase Invoice", "Purchase Order"):
        if not names[source_dt]:
            continue
        rows = frappe.get_all(
            reference_child,
            filters={type_field: source_dt, name_field: ["in", list(names[source_dt])]},
            fields=["parent", type_field, name_field], limit_page_length=10000,
        )
        for row in rows:
            if not can_read_document(payment_dt, row.parent):
                continue
            if row.parent not in names[payment_dt]: names[payment_dt].add(row.parent); changed = True
            _add_edge(edges, source_dt, row.get(name_field), payment_dt, row.parent, "paid_by")
    return changed


def build_procurement_graph(project, max_rounds=8):
    names = _seed_names(project)
    edges = {}
    for _ in range(max_rounds):
        changed = _expand_direct(names, edges)
        changed = _expand_children(names, edges) or changed
        changed = _expand_payments(names, edges) or changed
        if not changed:
            break

    nodes = []
    for spec in PROCUREMENT_NODE_SPECS:
        doctype = spec["doctype"]
        if not names[doctype] or not can_read_doctype(doctype):
            continue
        submittable, workflow_field = _status_context(doctype)
        fields = list(dict.fromkeys(["name", *DISPLAY_CANDIDATES, STATUS_FIELDS.get(doctype, "status"), *([workflow_field] if workflow_field else []), *spec.get("date_fields", ())]))
        for row in _get_rows(doctype, {"name": ["in", list(names[doctype])]}, fields):
            nodes.append(_node(spec, row, submittable, workflow_field))
    visible = {node["id"] for node in nodes}
    visible_edges = [edge for edge in edges.values() if edge["source"] in visible and edge["target"] in visible]
    nodes.sort(key=lambda item: (PROCUREMENT_STAGES.index(item["stage"]), str(item.get("date") or ""), item["name"]))
    return {"cycle": "Procurement", "project": project, "stages": PROCUREMENT_STAGES, "nodes": nodes, "edges": visible_edges}


def build_registered_cycle(project, cycle, cycle_spec):
    """Build a safe direct-link graph for a declaratively registered cycle."""
    node_specs = cycle_spec["nodes"]
    names = defaultdict(set)
    edges = {}
    for spec in node_specs:
        doctype = spec["doctype"]
        if not can_read_doctype(doctype):
            continue
        for field in spec.get("project_fields", ()):
            if field in _meta_fields(doctype):
                names[doctype].update(frappe.get_list(doctype, filters={field: project}, pluck="name", limit_page_length=5000))
    for parent_dt, child_dt, project_field in cycle_spec.get("child_seeds", ()):
        if not (can_read_doctype(parent_dt) and frappe.db.exists("DocType", child_dt)):
            continue
        child_fields = _meta_fields(child_dt)
        if project_field not in child_fields:
            continue
        for parent in frappe.get_all(child_dt, filters={project_field: project}, pluck="parent", limit_page_length=10000):
            if parent and can_read_document(parent_dt, parent):
                names[parent_dt].add(parent)
    # Expand both upstream and downstream direct links until stable.
    for _ in range(8):
        changed = False
        for spec in node_specs:
            doctype = spec["doctype"]
            if not can_read_doctype(doctype):
                continue
            for field, source_dt in spec.get("links", ()):
                if field not in _meta_fields(doctype):
                    continue
                if names[doctype]:
                    for row in _get_rows(doctype, {"name": ["in", list(names[doctype])]}, ["name", field]):
                        source = row.get(field)
                        if source and can_read_document(source_dt, source):
                            if source not in names[source_dt]: names[source_dt].add(source); changed = True
                            _add_edge(edges, source_dt, source, doctype, row.name, field)
                if names[source_dt]:
                    for row in _get_rows(doctype, {field: ["in", list(names[source_dt])]}, ["name", field]):
                        if row.name not in names[doctype]: names[doctype].add(row.name); changed = True
                        _add_edge(edges, source_dt, row.get(field), doctype, row.name, field)
        if not changed: break
    nodes = []
    for spec in node_specs:
        doctype = spec["doctype"]
        if not names[doctype] or not can_read_doctype(doctype): continue
        submittable, workflow_field = _status_context(doctype)
        fields = list(dict.fromkeys(["name", *DISPLAY_CANDIDATES, STATUS_FIELDS.get(doctype, "status"), *([workflow_field] if workflow_field else []), *spec.get("date_fields", ())]))
        for row in _get_rows(doctype, {"name": ["in", list(names[doctype])]}, fields): nodes.append(_node(spec, row, submittable, workflow_field))
    visible = {node["id"] for node in nodes}
    visible_edges = [edge for edge in edges.values() if edge["source"] in visible and edge["target"] in visible]
    stages = cycle_spec["stages"]
    nodes.sort(key=lambda item: (stages.index(item["stage"]), str(item.get("date") or ""), item["name"]))
    return {"cycle": cycle, "project": project, "stages": stages, "nodes": nodes, "edges": visible_edges}
