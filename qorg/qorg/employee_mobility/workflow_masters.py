from __future__ import annotations

from collections.abc import Iterable

import frappe

DEFAULT_STYLES = {
    "Draft": "",
    "Approved": "Success",
    "Accepted": "Success",
    "Completed": "Success",
    "Closed": "Success",
    "Reconciled": "Success",
    "No Action": "Success",
    "Ready": "Info",
    "Assigned": "Info",
    "Trip Created": "Info",
    "In Progress": "Info",
    "Returned": "Info",
    "Submitted": "Info",
    "Employee Submitted": "Info",
    "Passed": "Success",
    "Supervisor Review": "Warning",
    "Finance Review": "Warning",
    "Security Review": "Warning",
    "Reconciliation Pending": "Warning",
    "HR Review": "Warning",
    "Action Pending": "Warning",
    "Report Pending": "Warning",
    "Settlement Pending": "Warning",
    "Follow-up Pending": "Warning",
    "Fleet Assignment": "Warning",
    "Pre-trip Check": "Warning",
    "Post-trip Check": "Warning",
    "Action Required": "Danger",
    "Rejected": "Danger",
    "Cancelled": "Danger",
}


def ensure_workflow_masters(
    *,
    states: Iterable[str],
    roles: Iterable[str],
    actions: Iterable[str],
    prompt_name: str | None = None,
    prompt_text: str | None = None,
) -> dict[str, list[str]]:
    """Create missing workflow master records and preserve every existing record.

    This is deliberately idempotent: existing Workflow State, Role, Workflow
    Action Master, and Workflow Prompt records are never recreated or overwritten.
    """
    result = {"states": [], "roles": [], "actions": [], "prompts": []}

    for role in sorted(set(filter(None, roles))):
        if frappe.db.exists("Role", role):
            continue
        frappe.get_doc({
            "doctype": "Role",
            "role_name": role,
            "desk_access": 1,
        }).insert(ignore_permissions=True)
        result["roles"].append(role)

    for state in sorted(set(filter(None, states))):
        if frappe.db.exists("Workflow State", state):
            continue
        frappe.get_doc({
            "doctype": "Workflow State",
            "workflow_state_name": state,
            "style": DEFAULT_STYLES.get(state, "Info"),
        }).insert(ignore_permissions=True)
        result["states"].append(state)

    for action in sorted(set(filter(None, actions))):
        if frappe.db.exists("Workflow Action Master", action):
            continue
        frappe.get_doc({
            "doctype": "Workflow Action Master",
            "workflow_action_name": action,
        }).insert(ignore_permissions=True)
        result["actions"].append(action)

    if (
        prompt_name
        and frappe.db.exists("DocType", "Workflow Prompt")
        and not frappe.db.exists("Workflow Prompt", prompt_name)
    ):
        meta = frappe.get_meta("Workflow Prompt")
        values = {"doctype": "Workflow Prompt"}
        if meta.has_field("prompt_name"):
            values["prompt_name"] = prompt_name
        else:
            values["name"] = prompt_name
        if meta.has_field("prompt_text"):
            values["prompt_text"] = prompt_text or prompt_name
        frappe.get_doc(values).insert(ignore_permissions=True)
        result["prompts"].append(prompt_name)

    return result
