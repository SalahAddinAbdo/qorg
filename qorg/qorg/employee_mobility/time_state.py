"""Business lifecycle for Employee Time Permission, separate from approval state."""
import frappe
from frappe import _

DOCTYPE = "Employee Time Permission"
RECONCILED = ("Matched", "Exceeded", "Not Required")
PROCESSED = ("Completed", "Not Required", "Waived")


def status_for(doc):
    if doc.get("docstatus") == 2:
        return "Cancelled"
    if doc.get("docstatus") != 1:
        return "Draft"
    # The fallback preserves historical closures until the post-model patch runs.
    if doc.get("permission_status") == "Closed" or (
        not doc.get("permission_status") and doc.get("workflow_state") == "Closed"
    ):
        return "Closed"
    if doc.get("reconciliation_status") in ("Missing Checkin", "Ambiguous"):
        return "HR Review"
    if doc.get("reconciliation_status") not in RECONCILED:
        return "Reconciliation Pending"
    if doc.get("processing_status") in PROCESSED:
        return "Ready to Close"
    return "Action Pending"


def is_closed(doc):
    return status_for(doc) == "Closed"


def active_workflow():
    row = frappe.db.get_value("Workflow", {"document_type": DOCTYPE, "is_active": 1},
                              ["name", "workflow_state_field"], as_dict=True)
    return row if isinstance(row, dict) else None


def _has_state(workflow, state):
    return bool(workflow and frappe.db.exists("Workflow Document State", {
        "parent": workflow["name"], "parenttype": "Workflow", "state": state, "doc_status": "1"
    }))


def managed_state_values(state):
    """Mirror operational events only into QOrg's standard workflow if configured.

    Other user-defined workflows remain governed by their native transitions.
    """
    workflow = active_workflow()
    if (workflow and workflow.get("name") == "Time Permission"
            and workflow.get("workflow_state_field") == "workflow_state"
            and _has_state(workflow, state)):
        return {"workflow_state": state}
    return {}


def workflow_owns_closure(doc):
    workflow = active_workflow()
    return bool(_has_state(workflow, "Closed") and doc.get(workflow["workflow_state_field"]) != "Closed")


def workflow_closing(doc, old):
    workflow = active_workflow()
    if not _has_state(workflow, "Closed"):
        return False
    field = workflow["workflow_state_field"]
    return doc.get(field) == "Closed" and (not old or old.get(field) != "Closed")


def close_block_reason(doc):
    if doc.docstatus != 1 or doc.reconciliation_status not in RECONCILED or doc.processing_status not in PROCESSED:
        return _("Complete reconciliation and all required processing before closing.")
    if doc.timing == "Full Shift" and (
        not doc.attendance_request or frappe.db.get_value("Attendance Request", doc.attendance_request, "docstatus") != 1
    ):
        return _("Submitted Attendance Request is required.")
    if doc.processing_status == "Completed":
        ref = ("Leave Application", doc.leave_application) if doc.treatment == "Convert to Leave" else (doc.payroll_doctype, doc.payroll_reference)
        if not all(ref) or frappe.db.get_value(ref[0], ref[1], "docstatus") != 1:
            return _("Submit the processing document before closing.")


def validate_close(doc):
    reason = close_block_reason(doc)
    if reason:
        frappe.throw(reason)
