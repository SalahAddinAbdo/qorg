"""Shared personal work policy. Read access is not assignment.

Organizational reports deliberately do not use this policy. All callers
still apply Frappe's native user and document permissions.
"""
from __future__ import annotations

import frappe

RESPONSIBLE = "custom_current_responsible_user"
TERMINAL_STATES = frozenset({
    "approved", "completed", "closed", "cancelled", "canceled", "rejected",
    "settled", "paid", "stopped", "waived", "resolved", "inactive", "archived",
    "returned", "withdrawn", "disqualified", "superseded", "expired", "amended",
    "template", "reversed", "not applicable",
})
EXPLICIT_ASSIGNMENTS = {
    "Task": "custom_user_id",
    "ToDo": "allocated_to",
    "Evaluation Assignment": "reviewer_user",
}


def active_workflow(doctype):
    if not frappe.db.exists("DocType", "Workflow"):
        return None
    name = frappe.db.get_value("Workflow", {"document_type": doctype, "is_active": 1}, "name")
    return frappe.get_cached_doc("Workflow", name) if name else None


def open_workflow_states(workflow):
    if not workflow:
        return None
    states = {row.get("state"): int(row.get("doc_status") or 0) for row in workflow.get("states") or []}
    # A final approved record with only a cancellation/amendment action is
    # not pending work. A draft review/return stage with a forward action is.
    return sorted({row.get("state") for row in workflow.get("transitions") or []
                   if states.get(row.get("state")) == 0 and states.get(row.get("next_state")) in (0, 1)
                   and row.get("state") != row.get("next_state")})


def _open_statuses(meta):
    df = meta.get_field("status")
    if not df or df.fieldtype != "Select":
        return None
    choices = [value.strip() for value in (df.options or "").splitlines() if value.strip()]
    return [value for value in choices if value.casefold() not in TERMINAL_STATES]


def is_open_document(doc, workflow=None):
    if int(doc.get("docstatus") or 0) != 0:
        return False
    if workflow:
        states = open_workflow_states(workflow)
        return doc.get(workflow.workflow_state_field) in (states or [])
    return str(doc.get("status") or "").strip().casefold() not in TERMINAL_STATES


def _constraint(filters, field, allowed):
    """Intersect a requested predicate with mandatory scope without broadening it."""
    existing = filters.get(field)
    if existing is not None:
        operator, value = existing if isinstance(existing, (list, tuple)) and len(existing) == 2 else ("=", existing)
        if operator == "=":
            allowed = [v for v in allowed if str(v) == str(value)]
        elif operator == "in" and isinstance(value, (list, tuple)):
            allowed = [v for v in allowed if any(str(v) == str(x) for x in value)]
        elif operator == "!=":
            allowed = [v for v in allowed if str(v) != str(value)]
        elif operator == "not in" and isinstance(value, (list, tuple)):
            allowed = [v for v in allowed if all(str(v) != str(x) for x in value)]
        elif operator == "is":
            allowed = [v for v in allowed if bool(v) == (value == "set")]
        else:
            raise ValueError("Configured predicate cannot be combined safely with personal work scope.")
    if not allowed:
        # A contradictory condition must never be dropped.
        filters["name"] = ["in", [""]]
        return
    filters[field] = allowed[0] if len(allowed) == 1 else ["in", allowed]


def personal_filters(doctype, filters=None, *, user=None, company=None):
    """Return the exact personal predicates used by both counts and navigation.

    Non-work master data is not an employee queue. Plain submittable documents
    without a responsibility field may appear only as the user's own drafts.
    """
    user = user or frappe.session.user
    if user != frappe.session.user or user == "Guest":
        raise ValueError("Current session user is required.")
    meta = frappe.get_meta(doctype)
    if meta.istable or meta.issingle:
        return None
    result = dict(filters or {})
    workflow = active_workflow(doctype)
    assignment = RESPONSIBLE if meta.has_field(RESPONSIBLE) else EXPLICIT_ASSIGNMENTS.get(doctype)
    if assignment and not meta.has_field(assignment):
        return None
    if not assignment and meta.is_submittable and not workflow:
        # Native unassigned drafts have a clear author. Never infer ownership
        # for an active workflow whose current assignee field is absent.
        assignment = "owner"
    if not assignment:
        return None
    _constraint(result, assignment, [user])
    _constraint(result, "docstatus", [0])
    if workflow:
        _constraint(result, workflow.workflow_state_field, open_workflow_states(workflow) or [])
    else:
        choices = _open_statuses(meta)
        if choices is not None:
            _constraint(result, "status", choices)
        elif not meta.is_submittable:
            # Without a defined active state, a non-submittable record is not a work queue.
            return None
    if company:
        if not meta.has_field("company"):
            return None
        _constraint(result, "company", [company])
    return result
