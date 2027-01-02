"""Permission-filtered evidence resolver for generic document journeys.

Evidence is intentionally conservative: direct Link fields and explicit outgoing
links only. Results use frappe.get_list (user permissions applied), never
frappe.get_all. Child-table and accounting-reference resolvers can be added as
explicit, tested adapters without weakening this contract.
"""
from __future__ import annotations

from collections import defaultdict

import frappe

from qorg.qorg.experience.journey_metrics import get_document_metrics, completion_from_metrics

MAX_EVIDENCE_PER_STAGE = 20
STATUS_FIELDS = ("workflow_state", "status")
COMPLETED = {"completed", "closed", "approved", "paid", "settled", "submitted", "finished", "accepted"}
BLOCKED = {"blocked", "rejected", "on hold", "failed"}
CANCELLED = {"cancelled", "canceled"}


def _can_read(doctype, name=None):
    return bool(frappe.has_permission(doctype, "read", name))


def _state(row):
    if int(row.get("docstatus") or 0) == 2:
        return "cancelled"
    value = str(row.get("workflow_state") or row.get("status") or "").strip().lower()
    if value in BLOCKED:
        return "blocked"
    if value in CANCELLED:
        return "cancelled"
    if value in COMPLETED or int(row.get("docstatus") or 0) == 1:
        return "completed"
    return "active"


def _display_fields(doctype):
    meta = frappe.get_meta(doctype)
    fields = ["name", "docstatus", "modified"]
    for fieldname in STATUS_FIELDS:
        if meta.has_field(fieldname):
            fields.append(fieldname)
    if doctype == "Budget Line" and meta.has_field("is_group"):
        fields.append("is_group")
    title_field = meta.title_field
    if title_field and meta.has_field(title_field):
        fields.append(title_field)
    return list(dict.fromkeys(fields))


def _direct_incoming(stage_doctype, source_doctype, source_name):
    if not frappe.db.exists("DocType", stage_doctype) or not _can_read(stage_doctype):
        return []
    meta = frappe.get_meta(stage_doctype)
    link_fields = [field.fieldname for field in meta.fields if field.fieldtype == "Link" and field.options == source_doctype]
    if not link_fields:
        return []
    filters = [[stage_doctype, fieldname, "=", source_name] for fieldname in link_fields]
    # OR across all direct links to the source document.
    return frappe.get_list(
        stage_doctype,
        or_filters=filters,
        fields=_display_fields(stage_doctype),
        order_by="modified desc",
        limit_page_length=MAX_EVIDENCE_PER_STAGE,
    )


def _outgoing(doc, stage_doctype):
    rows = []
    for field in doc.meta.fields:
        if field.fieldtype != "Link" or field.options != stage_doctype:
            continue
        name = doc.get(field.fieldname)
        if not name or not frappe.db.exists(stage_doctype, name) or not _can_read(stage_doctype, name):
            continue
        values = frappe.db.get_value(stage_doctype, name, _display_fields(stage_doctype), as_dict=True)
        if values:
            rows.append(values)
    return rows[:MAX_EVIDENCE_PER_STAGE]


def _deduplicate(rows):
    result = []
    seen = set()
    for row in rows:
        name = row.get("name")
        if not name or name in seen:
            continue
        seen.add(name)
        result.append(row)
    return result


def make_evidence(doctype, row, source="resolved_link"):
    """A cancelled record cannot be resurrected by operational amounts."""
    state = _state(row)
    # Operational participation statuses are distinct from Frappe docstatus.
    # A submitted service log is awaiting verification, not completed work.
    if int(row.get("docstatus") or 0) != 2:
        status = str(row.get("status") or "").lower().strip()
        terminal = {
            "Participation Application": {"selected": "completed", "rejected": "blocked",
                                          "withdrawn": "cancelled", "cancelled": "cancelled",
                                          "screened out": "blocked"},
            "Participation Service Log": {"verified": "completed", "rejected": "cancelled"},
            "Participation Certificate": {"issued": "completed", "revoked": "cancelled"},
            "Participation Engagement": {"active": "completed", "completed": "completed",
                                         "suspended": "blocked", "terminated": "cancelled",
                                         "withdrawn": "cancelled", "cancelled": "cancelled"},
        }
        if doctype in terminal:
            state = terminal[doctype].get(status, "active")
    metrics = get_document_metrics(doctype, row.get("name"))
    if state not in {"cancelled", "blocked"}:
        if int(row.get("docstatus") or 0) == 0 and frappe.get_meta(doctype).is_submittable:
            # Setup approval is a completed stage even though the managed
            # process is submitted only after the final award and closure.
            if doctype == "Procurement Process" and row.get("status") not in (None,"","Draft Setup"):
                state = "completed"
            else:
                state = "active"
        else:
            state = completion_from_metrics(doctype, metrics) or state
    result = {"doctype": doctype, "name": row.get("name"), "state": state,
              "docstatus": int(row.get("docstatus") or 0),
              "modified": row.get("modified"), "source": source, "metrics": metrics}
    if doctype == "Budget Line":
        result["is_group"] = bool(int(row.get("is_group") or 0))
    return result


def resolve_stage_evidence(doc, stages):
    evidence = defaultdict(list)
    for stage in stages:
        target = stage.get("doctype")
        if not target:
            continue
        if target == doc.doctype:
            rows = [doc]
        else:
            rows = _outgoing(doc, target)
            rows.extend(_direct_incoming(target, doc.doctype, doc.name))
        for row in _deduplicate(rows):
            evidence[stage["key"]].append(make_evidence(target, row))
    return dict(evidence)


def summarize_evidence(items, policy=None):
    """Summarize only actual evidence; cancelled records never complete a stage."""
    if not items:
        return "available"
    live = [item for item in items if item.get("state") != "cancelled"]
    if not live:
        return "cancelled"
    states = [item.get("state") for item in live]
    if "blocked" in states:
        return "blocked"
    if "returned" in states:
        return "returned"
    if "reopened" in states:
        return "reopened"
    if "partial" in states:
        return "partial"
    if policy == "Submitted Document" and all(item.get("docstatus") == 1 for item in live):
        return "completed"
    if policy == "Saved Document":
        return "completed" if any(state != "cancelled" for state in states) else "cancelled"
    if policy == "Any Linked Document":
        return "completed" if "completed" in states else "active"
    if all(state == "completed" for state in states):
        return "completed"
    if "completed" in states:
        return "partial"
    return "active"


def summarize_budget_line_evidence(items):
    """A grouping node is not an approved budget allocation.

    Keep group links visible in the journey but judge progress by actual
    leaf allocations. The non-submittable Budget Line uses its native status.
    When the capped evidence list is full, avoid claiming all lines complete.
    """
    leaves = [item for item in items if not item.get("is_group")]
    if not leaves:
        return "active" if items else "available"
    state = summarize_evidence(leaves, "Workflow or Status")
    if state == "completed" and len(items) >= MAX_EVIDENCE_PER_STAGE:
        return "partial"
    return state


def resolve_project_task_stage(doc, project):
    """Summarize readable project tasks by native Task status, not workflow.

    Limit displayed evidence only; an older unfinished task must still affect
    completion. The caller has already verified read access to the root.
    """
    rows = []
    if project and _can_read("Task"):
        rows = frappe.get_list(
            "Task", filters={"project": project},
            fields=["name", "status", "docstatus", "modified"],
            order_by="modified desc", limit_page_length=0,
        )
    if doc.doctype == "Task":
        # Include the current readable document even when it is not returned
        # by list permissions (or when it is a standalone task).
        rows = _deduplicate([doc, *rows])
    items = [
        {
            "doctype": "Task",
            "name": row.get("name"),
            "state": _task_state(row),
            "modified": row.get("modified"),
            "metrics": {},
        }
        for row in rows
    ]
    return {
        "state": summarize_evidence(items, "Workflow or Status"),
        "count": len(items),
        "evidence": items[:MAX_EVIDENCE_PER_STAGE],
    }


def _task_state(row):
    status = str(row.get("status") or "").strip().lower()
    if int(row.get("docstatus") or 0) == 2 or status in CANCELLED:
        return "cancelled"
    if status in BLOCKED:
        return "blocked"
    return "completed" if status == "completed" else "active"
