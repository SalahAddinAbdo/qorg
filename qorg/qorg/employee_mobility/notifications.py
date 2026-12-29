import frappe

from qorg.qorg.employee_mobility.notify_setup import provision_notifications, repair_default_trigger

NOTIFICATIONS = (
    {
        "name": "Time Approval",
        "doctype": "Employee Time Permission",
        "event": "Value Change",
        "value_changed": "workflow_state",
        "condition": "doc.docstatus == 0 and doc.workflow_state == 'Supervisor Review'",
        "subject": "{{ _('[Action Required] Time Permission') }} {{ doc.name }}",
        "message": "<p>{{ _('A time permission requires review.') }}</p><p><strong>{{ doc.employee_name }}</strong> · {{ doc.permission_date }} · {{ doc.requested_minutes }} {{ _('minutes') }}</p>",
        "recipients": ({"receiver_by_document_field": "custom_current_responsible_user"},),
    },
    {
        "name": "Time Result",
        "doctype": "Employee Time Permission",
        "event": "Value Change",
        "value_changed": "workflow_state",
        "condition": "doc.docstatus == 0 and doc.workflow_state == 'Rejected'",
        "subject": "{{ _('Time Permission Result') }} {{ doc.name }}",
        "message": "<p>{{ _('Your time permission status is') }} <strong>{{ doc.workflow_state }}</strong>.</p><p>{{ doc.limit_message or '' }}</p>",
        "recipients": ({"receiver_by_document_field": "owner"},),
    },
    {
        "name": "Time Submitted", "doctype": "Employee Time Permission", "event": "Submit",
        "condition": "doc.docstatus == 1",
        "subject": "{{ _('Time Permission Submitted') }} {{ doc.name }}",
        "message": "<p>{{ _('Your time permission has been submitted.') }}</p>",
        "recipients": ({"receiver_by_document_field": "owner"},),
    },
    {
        "name": "Time Exception", "doctype": "Employee Time Permission", "event": "Value Change",
        "value_changed": "reconciliation_status", "condition": "doc.reconciliation_status in ('Missing Checkin', 'Ambiguous')",
        "subject": "{{ _('Time Reconciliation Exception') }} {{ doc.name }}",
        "message": "<p>{{ _('Attendance reconciliation requires HR review.') }}</p>",
        "recipients": ({"receiver_by_role": "HR User"},),
    },
    {
        "name": "Time Action", "doctype": "Employee Time Permission", "event": "Value Change",
        "value_changed": "permission_status", "condition": "doc.docstatus == 1 and doc.permission_status == 'Action Pending'",
        "subject": "{{ _('Time Action Required') }} {{ doc.name }}",
        "message": "<p>{{ _('A reconciled time permission requires HR or payroll processing.') }}</p>",
        "recipients": ({"receiver_by_role": "HR Manager"},),
    },
    {
        "name": "Travel Approval", "doctype": "Travel Request", "event": "Value Change", "value_changed": "workflow_state",
        "condition": "doc.workflow_state in ('Supervisor Review', 'Finance Review', 'Security Review')", "subject": "{{ _('Travel Approval') }} {{ doc.name }}",
        "message": "<p>{{ _('A Travel Request requires review.') }}</p>", "recipients": ({"receiver_by_document_field": "custom_current_responsible_user"},),
    },
    {
        "name": "Travel Ready", "doctype": "Travel Request", "event": "Submit",
        "condition": "doc.docstatus == 1", "subject": "{{ _('Travel Approved') }} {{ doc.name }}",
        "message": "<p>{{ _('The Travel Request is approved and ready for arrangements.') }}</p>", "recipients": ({"receiver_by_document_field": "owner"},),
    },
    {
        "name": "Report Due", "doctype": "Travel Report", "event": "Days Before", "date_changed": "report_due", "days_in_advance": 0,
        "condition": "doc.docstatus == 0", "subject": "{{ _('Travel Report Due') }} {{ doc.name }}",
        "message": "<p>{{ _('The Travel Report is due.') }}</p>", "recipients": ({"receiver_by_document_field": "owner"},),
    },
    {
        "name": "Settlement Due", "doctype": "Travel Request", "event": "Custom",
        "condition": "doc.docstatus == 1 and doc.qorg_settlement_status in ('Employee Payable', 'Employee Recoverable', 'Partially Settled')", "subject": "{{ _('Travel Settlement') }} {{ doc.name }}",
        "message": "<p>{{ _('Travel settlement requires financial action.') }}</p>", "recipients": ({"receiver_by_role": "Accounts User"},),
    },
    {
        "name": "Missing Travel Report", "doctype": "Travel Request", "event": "Custom",
        "condition": "doc.docstatus == 1 and doc.qorg_returned",
        "subject": "{{ _('Travel Report Due') }} {{ doc.name }}",
        "message": "<p>{{ _('Please create and submit the required Travel Report.') }}</p>",
        "recipients": ({"receiver_by_document_field": "owner"},),
    },
)


# Exact previous triggers; upgrades leave custom conditions and channels intact.
LEGACY_TRIGGERS = {
    "Time Result": {"event":"Value Change", "value_changed":"workflow_state",
                    "condition":"doc.workflow_state in ('Approved', 'Rejected')"},
    "Settlement Due": {"event":"Value Change", "value_changed":"qorg_settlement_status",
                       "condition":"doc.qorg_settlement_status in ('Employee Payable', 'Employee Recoverable', 'Partially Settled')"},
    "Time Approval": {"event":"Value Change", "value_changed":"workflow_state",
                      "condition":"doc.workflow_state == 'Pending Approval'"},
    "Time Action": {"event":"Value Change", "value_changed":"workflow_state",
                    "condition":"doc.workflow_state == 'Action Pending'"},
    "Travel Ready": {"event":"Value Change", "value_changed":"workflow_state",
                     "condition":"doc.workflow_state == 'Approved'"},
    "Report Due": {"event":"Days Before", "condition":"doc.workflow_state not in ('Accepted', 'Closed')"},
}


def _can_split_result(existing, spec):
    """Only split the stock result rule; customized delivery stays intact."""
    from .notify_setup import default_recipient_route
    if not default_recipient_route(existing, spec):
        return False
    if (existing.channel != "Email" or existing.subject != spec["subject"]
            or existing.message != spec["message"] or existing.get("email_template")
            or existing.get("set_property_after_alert") or existing.get("attach_print")
            or existing.get("attach_files") or existing.get("send_system_notification")
            or existing.get("sender") or existing.get("sender_email")):
        return False
    current = {key: existing.get(key) or "" for key in ("event", "value_changed", "condition")}
    return current in (LEGACY_TRIGGERS["Time Result"],
                       {key: spec.get(key) or "" for key in current})


def provision():
    by_name = {spec["name"]: spec for spec in NOTIFICATIONS}
    existing = frappe.get_doc("Notification", "Time Result") if frappe.db.exists("Notification", "Time Result") else None
    split = not existing or _can_split_result(existing, by_name["Time Result"])
    # Respect a separately customized notification of the same name.
    if frappe.db.exists("Notification", "Time Submitted"):
        submitted = frappe.get_doc("Notification", "Time Submitted")
        from .notify_setup import default_recipient_route
        split = split and default_recipient_route(submitted, by_name["Time Submitted"])
        split = split and submitted.event == "Submit" and submitted.condition == by_name["Time Submitted"]["condition"]
    specs = []
    for spec in NOTIFICATIONS:
        if spec["name"] == "Time Submitted":
            if not split:
                continue
            if existing:
                spec = dict(spec, enabled=existing.enabled)
        specs.append(spec)
    result = provision_notifications(specs)
    for spec in NOTIFICATIONS:
        if spec["name"] in LEGACY_TRIGGERS and (spec["name"] != "Time Result" or split):
            result.append({"name": spec["name"] + " trigger",
                           "status": repair_default_trigger(spec, LEGACY_TRIGGERS[spec["name"]])})
    if not split:
        result.append({"name": "Time Result split", "status": "customized"})
    return result
