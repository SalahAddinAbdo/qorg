import frappe

from qorg.qorg.employee_mobility.workflow_masters import ensure_workflow_masters

WORKFLOW = "Time Permission"
STATES = (
    ("Draft", 0, "Employee"),
    ("Supervisor Review", 0, "HR User"),
    ("Approved", 1, "HR User"),
    ("Reconciliation Pending", 1, "HR User"),
    ("HR Review", 1, "HR User"),
    ("Reconciled", 1, "HR User"),
    ("Action Pending", 1, "HR User"),
    ("No Action", 1, "HR User"),
    ("Closed", 1, "HR User"),
    ("Rejected", 0, "Employee"),
    ("Cancelled", 2, "HR User"),
)
TRANSITIONS = (
    ("Draft", "Submit", "Supervisor Review", "Employee", 1),
    ("Rejected", "Resubmit", "Supervisor Review", "Employee", 1),
    ("Supervisor Review", "Approve", "Approved", "HR User", 0),
    ("Supervisor Review", "Reject", "Rejected", "HR User", 0),
    ("Reconciled", "Require Action", "Action Pending", "HR User", 0),
    ("Reconciled", "No Action", "No Action", "HR User", 0),
    ("Action Pending", "Close", "Closed", "HR User", 0),
    ("No Action", "Close", "Closed", "HR User", 0),
    ("Closed", "Cancel", "Cancelled", "HR User", 0),
)


def provision():
    masters = ensure_workflow_masters(
        states=(row[0] for row in STATES),
        roles=(row[2] for row in STATES),
        actions=(row[1] for row in TRANSITIONS),
    )

    existing = frappe.db.exists("Workflow", WORKFLOW)
    doc = frappe.get_doc("Workflow", existing) if existing else frappe.new_doc("Workflow")
    if existing:
        return {"status": "preserved", "name": doc.name, "masters": masters}

    if not existing:
        doc.workflow_name = WORKFLOW
        doc.document_type = "Employee Time Permission"
        doc.workflow_state_field = "workflow_state"

    if not existing:
        # Never reactivate an intentionally disabled workflow or replace another active one.
        doc.is_active = int(not frappe.db.exists("Workflow", {"document_type": "Employee Time Permission", "is_active": 1}))
    doc.states = []
    doc.transitions = []
    for state, status, role in STATES:
        doc.append("states", {"state": state, "doc_status": status, "allow_edit": role})
    for state, action, next_state, role, self_ok in TRANSITIONS:
        doc.append("transitions", {
            "state": state,
            "action": action,
            "next_state": next_state,
            "allowed": role,
            "allow_self_approval": self_ok,
        })
    doc.send_email_alert = 0
    doc.flags.ignore_permissions = True
    doc.save()
    return {
        "status": "updated" if existing else "created",
        "name": doc.name,
        "masters": masters,
    }

