import frappe
from qorg.qorg.employee_lifecycle.training import cancel_assessment, generate_follow_ups, submit_assessment, sync_training_result

@frappe.whitelist(methods=["POST"])
def submit(name):
    return submit_assessment(name)

@frappe.whitelist(methods=["POST"])
def cancel(name, reason):
    return cancel_assessment(name, reason)

@frappe.whitelist(methods=["POST"])
def recalculate(training_event):
    frappe.get_doc("Training Event", training_event).check_permission("write")
    return sync_training_result(training_event, require_permission=True)

@frappe.whitelist(methods=["POST"])
def create_follow_ups(training_event):
    frappe.get_doc("Training Event", training_event).check_permission("write")
    return generate_follow_ups(training_event)
