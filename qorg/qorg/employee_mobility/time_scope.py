"""Shared reservation predicate for time-permission policy and overlap checks."""
import re
import frappe

DOCTYPE = "Employee Time Permission"


def non_rejected_draft_condition(alias=None):
    """A rejected draft is excluded only by the currently active workflow.

    Submitted permissions always count; a stale or inactive workflow field
    must not release an approved reservation. Custom state field names must
    resolve to real, safe columns in the permission model.
    """
    field = frappe.db.get_value("Workflow",
        {"document_type": DOCTYPE, "is_active": 1}, "workflow_state_field")
    if (not isinstance(field, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", field)
            or not frappe.get_meta(DOCTYPE).has_field(field)
            or not frappe.db.has_column(DOCTYPE, field)):
        return "1=1"
    prefix = f"{alias}." if alias else ""
    return f"({prefix}docstatus != 0 or coalesce({prefix}`{field}`,'') != 'Rejected')"
