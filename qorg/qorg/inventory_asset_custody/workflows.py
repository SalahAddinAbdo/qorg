from __future__ import annotations

import frappe

VALID_WORKFLOW_STYLES = {
    "",
    "Primary",
    "Info",
    "Success",
    "Warning",
    "Danger",
    "Inverse",
}

WORKFLOW_STATES = (
    ("Pending Handover", "Warning"),
    ("Acknowledged", "Success"),
    ("Discrepancy Review", "Danger"),
    ("Active Custody", "Info"),
    ("Returned", "Success"),
    ("Under Investigation", "Warning"),
    ("Decision Pending", "Warning"),
    ("Resolved", "Success"),
    ("Counting", "Info"),
    ("Recount Required", "Warning"),
    ("Pending Approval", "Warning"),
    ("Approved", "Success"),
)

FINAL_STATES = {"Acknowledged", "Returned", "Resolved", "Approved"}
SELECT_NEXT_USER_PROMPT = "Select Next User"
SELECT_NEXT_USER_PROMPT_TEXT = "Select the next responsible user who has the required target role."

COUNT_READY = "doc.snapshot_locked == 1 and doc.recount_required == 0 and doc.variance_status in ('No Variance', 'Variance Found')"
VERIFICATION_CONDITION_REPAIRS = {
    ("Draft", "Start Counting", "Counting"): ("", "doc.snapshot_locked == 1"),
    ("Counting", "Submit for Approval", "Pending Approval"): ("doc.recount_required == 0", COUNT_READY),
    ("Recount Required", "Complete Recount", "Pending Approval"): ("doc.recount_required == 0", COUNT_READY),
    ("Pending Approval", "Approve", "Approved"): ("doc.snapshot_locked == 1", COUNT_READY),
}

WORKFLOWS = {
    "Stock Handover Approval": {
        "document_type": "Stock Handover",
        "states": (
            ("Draft", 0, "Stock User"),
            ("Pending Handover", 0, "Stock User"),
            ("Acknowledged", 1, "Stock Manager"),
            ("Discrepancy Review", 0, "Stock Manager"),
        ),
        "transitions": (
            ("Draft", "Prepare Handover", "Pending Handover", "Stock User", ""),
            ("Pending Handover", "Acknowledge", "Acknowledged", "Stock Manager", "doc.fully_acknowledged == 1"),
            ("Pending Handover", "Review Discrepancy", "Discrepancy Review", "Stock Manager", "doc.discrepancy_status == 'Open'"),
        ),
    },
    "Asset Custody Approval": {
        "document_type": "Asset Custody",
        "states": (
            ("Draft", 0, "Asset User"),
            ("Pending Handover", 0, "Asset User"),
            ("Active Custody", 1, "Asset Manager"),
            ("Returned", 1, "Asset Manager"),
        ),
        "transitions": (
            ("Draft", "Prepare Handover", "Pending Handover", "Asset User", ""),
            ("Pending Handover", "Activate Custody", "Active Custody", "Asset Manager", "doc.recipient_declaration == 1"),
            ("Active Custody", "Confirm Return", "Returned", "Asset Manager", "doc.actual_return_date"),
        ),
    },
    "Incident Resolution": {
        "document_type": "Asset Incident",
        "states": (
            ("Draft", 0, "Stock User"),
            ("Under Investigation", 0, "Stock Manager"),
            ("Decision Pending", 0, "Stock Manager"),
            ("Resolved", 1, "Stock Manager"),
        ),
        "transitions": (
            ("Draft", "Start Investigation", "Under Investigation", "Stock Manager", ""),
            ("Under Investigation", "Submit Decision", "Decision Pending", "Stock Manager", "doc.decision != 'Pending'"),
            ("Decision Pending", "Resolve", "Resolved", "Stock Manager", "doc.decision != 'Pending'"),
        ),
    },
    "Verification Approval": {
        "document_type": "Physical Verification",
        "states": (
            ("Draft", 0, "Stock User"),
            ("Counting", 0, "Stock User"),
            ("Recount Required", 0, "Stock User"),
            ("Pending Approval", 0, "Stock Manager"),
            ("Approved", 1, "Stock Manager"),
        ),
        "transitions": (
            ("Draft", "Start Counting", "Counting", "Stock User", "doc.snapshot_locked == 1"),
            ("Counting", "Request Recount", "Recount Required", "Stock Manager", ""),
            ("Counting", "Submit for Approval", "Pending Approval", "Stock User", COUNT_READY),
            ("Recount Required", "Complete Recount", "Pending Approval", "Stock User", COUNT_READY),
            ("Pending Approval", "Approve", "Approved", "Stock Manager", COUNT_READY),
        ),
    },
}


INTAKE_TRANSITIONS = {
    "Stock Handover Approval": {("Draft", "Prepare Handover", "Pending Handover")},
    "Asset Custody Approval": {("Draft", "Prepare Handover", "Pending Handover")},
    "Verification Approval": {("Draft", "Start Counting", "Counting"),
        ("Counting", "Submit for Approval", "Pending Approval"),
        ("Recount Required", "Complete Recount", "Pending Approval")},
}


def _ensure_workflow_state(name: str, style: str) -> None:
    if style not in VALID_WORKFLOW_STYLES:
        frappe.throw(f"Unsupported Workflow State style: {style}")

    existing = frappe.db.exists("Workflow State", name)
    if not existing:
        frappe.get_doc(
            {
                "doctype": "Workflow State",
                "workflow_state_name": name,
                "style": style,
            }
        ).insert(ignore_permissions=True)
        return

    current_style = frappe.db.get_value("Workflow State", existing, "style") or ""
    if current_style != style:
        frappe.db.set_value(
            "Workflow State",
            existing,
            "style",
            style,
            update_modified=False,
        )



def _ensure_workflow_prompt(name: str, prompt_text: str) -> None:
    if frappe.db.exists("Workflow Prompt", name):
        return
    frappe.get_doc(
        {
            "doctype": "Workflow Prompt",
            "prompt_name": name,
            "prompt_text": prompt_text,
        }
    ).insert(ignore_permissions=True)


def _ensure_role(name: str) -> None:
    if frappe.db.exists("Role", name):
        return
    frappe.get_doc(
        {
            "doctype": "Role",
            "role_name": name,
            "desk_access": 1,
        }
    ).insert(ignore_permissions=True)


def _ensure_workflow_action(name: str) -> None:
    if frappe.db.exists(
        "Workflow Action Master", {"workflow_action_name": name}
    ):
        return
    frappe.get_doc(
        {
            "doctype": "Workflow Action Master",
            "workflow_action_name": name,
        }
    ).insert(ignore_permissions=True)

def _routing_for(next_state: str) -> str:
    return "Clear Responsibility" if next_state in FINAL_STATES else "Select Next User"


def _state_roles(definition: dict) -> dict[str, str]:
    return {state: role for state, _doc_status, role in definition["states"]}


def _build_workflow(name: str, definition: dict):
    workflow = frappe.new_doc("Workflow")
    workflow.workflow_name = name
    workflow.document_type = definition["document_type"]
    workflow.is_active = 1
    workflow.send_email_alert = 0
    workflow.workflow_state_field = "workflow_state"

    for state, doc_status, role in definition["states"]:
        workflow.append(
            "states",
            {
                "state": state,
                "doc_status": doc_status,
                "allow_edit": role,
            },
        )

    transition_meta = frappe.get_meta("Workflow Transition")
    routing_enabled = transition_meta.has_field("custom_responsibility_routing")
    target_role_enabled = transition_meta.has_field("custom_target_role")
    prompt_enabled = transition_meta.has_field("custom_workflow_prompt")
    state_roles = _state_roles(definition)

    for state, action, next_state, role, condition in definition["transitions"]:
        row = {
            "state": state,
            "action": action,
            "next_state": next_state,
            "allowed": role,
            "condition": condition,
            "allow_self_approval": int((state, action, next_state) in INTAKE_TRANSITIONS.get(name, set())),
        }
        if routing_enabled:
            routing = _routing_for(next_state)
            row["custom_responsibility_routing"] = routing
            if routing == "Select Next User":
                if target_role_enabled:
                    row["custom_target_role"] = state_roles[next_state]
                if prompt_enabled:
                    row["custom_workflow_prompt"] = SELECT_NEXT_USER_PROMPT
        workflow.append("transitions", row)

    return workflow


def repair_verification_conditions(workflow):
    """Tighten only unchanged, app-provisioned transition conditions."""
    if workflow.document_type != "Physical Verification" or workflow.workflow_state_field != "workflow_state":
        return False
    changed = False
    for row in workflow.transitions:
        repair = VERIFICATION_CONDITION_REPAIRS.get((row.state, row.action, row.next_state))
        if repair and (row.condition or "") == repair[0]:
            row.condition = repair[1]
            changed = True
    return changed


def persist_verification_repairs(workflow):
    """Upgrade individual known transition fields without re-saving legacy Workflow.

    Older apps may have missing routing fields on unrelated transition rows.
    Do not invoke parent validation or modify custom transition conditions.
    """
    if workflow.document_type != "Physical Verification" or workflow.workflow_state_field != "workflow_state":
        return False
    before = {row.name: row.condition for row in workflow.transitions}
    repair_verification_conditions(workflow)
    meta = frappe.get_meta("Workflow Transition")
    roles = _state_roles(WORKFLOWS["Verification Approval"])
    changed = False
    for row in workflow.transitions:
        key = (row.state, row.action, row.next_state)
        values = {}
        if row.condition != before[row.name]:
            values["condition"] = row.condition
        # Backfill absent routing metadata, only on recognizable built-in rows.
        repair = VERIFICATION_CONDITION_REPAIRS.get(key)
        if (repair and (row.condition or "") in repair
                and row.get("custom_responsibility_routing") == "Select Next User"):
            if meta.has_field("custom_target_role") and not row.get("custom_target_role") and roles.get(row.next_state):
                values["custom_target_role"] = roles[row.next_state]
            if meta.has_field("custom_workflow_prompt") and not row.get("custom_workflow_prompt"):
                values["custom_workflow_prompt"] = SELECT_NEXT_USER_PROMPT
        if values:
            frappe.db.set_value("Workflow Transition", row.name, values, update_modified=False)
            changed = True
    if changed:
        frappe.clear_document_cache("Workflow", workflow.name)
        frappe.clear_cache(doctype=workflow.document_type)
    return changed


def provision_workflows():
    roles = {
        role
        for definition in WORKFLOWS.values()
        for _state, _doc_status, role in definition["states"]
    } | {
        role
        for definition in WORKFLOWS.values()
        for _state, _action, _next_state, role, _condition in definition["transitions"]
    }
    for role in sorted(roles):
        _ensure_role(role)

    _ensure_workflow_prompt(
        SELECT_NEXT_USER_PROMPT,
        SELECT_NEXT_USER_PROMPT_TEXT,
    )

    for name, style in WORKFLOW_STATES:
        _ensure_workflow_state(name, style)

    actions = {
        action
        for definition in WORKFLOWS.values()
        for _state, action, _next_state, _role, _condition in definition["transitions"]
    }
    for action in sorted(actions):
        _ensure_workflow_action(action)

    for name, definition in WORKFLOWS.items():
        if frappe.db.exists("Workflow", name):
            if name == "Verification Approval":
                workflow = frappe.get_doc("Workflow", name)
                persist_verification_repairs(workflow)
            continue
        _build_workflow(name, definition).insert(ignore_permissions=True)
