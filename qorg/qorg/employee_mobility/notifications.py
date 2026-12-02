from qorg.qorg.employee_mobility.notify_setup import provision_notifications

NOTIFICATIONS = (
    {
        "name": "Time Approval",
        "doctype": "Employee Time Permission",
        "event": "Value Change",
        "value_changed": "workflow_state",
        "condition": "doc.workflow_state == 'Pending Approval'",
        "subject": "{{ _('[Action Required] Time Permission') }} {{ doc.name }}",
        "message": "<p>{{ _('A time permission requires review.') }}</p><p><strong>{{ doc.employee_name }}</strong> · {{ doc.permission_date }} · {{ doc.requested_minutes }} {{ _('minutes') }}</p>",
        "recipients": ({"receiver_by_document_field": "custom_current_responsible_user"},),
    },
    {
        "name": "Time Result",
        "doctype": "Employee Time Permission",
        "event": "Value Change",
        "value_changed": "workflow_state",
        "condition": "doc.workflow_state in ('Approved', 'Rejected')",
        "subject": "{{ _('Time Permission Result') }} {{ doc.name }}",
        "message": "<p>{{ _('Your time permission status is') }} <strong>{{ doc.workflow_state }}</strong>.</p><p>{{ doc.limit_message or '' }}</p>",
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
        "value_changed": "workflow_state", "condition": "doc.workflow_state == 'Action Pending'",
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
        "name": "Travel Ready", "doctype": "Travel Request", "event": "Value Change", "value_changed": "workflow_state",
        "condition": "doc.workflow_state == 'Approved'", "subject": "{{ _('Travel Approved') }} {{ doc.name }}",
        "message": "<p>{{ _('The Travel Request is approved and ready for arrangements.') }}</p>", "recipients": ({"receiver_by_document_field": "owner"},),
    },
    {
        "name": "Report Due", "doctype": "Travel Report", "event": "Days Before", "date_changed": "report_due", "days_in_advance": 0,
        "condition": "doc.workflow_state not in ('Accepted', 'Closed')", "subject": "{{ _('Travel Report Due') }} {{ doc.name }}",
        "message": "<p>{{ _('The Travel Report is due.') }}</p>", "recipients": ({"receiver_by_document_field": "owner"},),
    },
    {
        "name": "Settlement Due", "doctype": "Travel Request", "event": "Value Change", "value_changed": "qorg_settlement_status",
        "condition": "doc.qorg_settlement_status in ('Employee Payable', 'Employee Recoverable', 'Partially Settled')", "subject": "{{ _('Travel Settlement') }} {{ doc.name }}",
        "message": "<p>{{ _('Travel settlement requires financial action.') }}</p>", "recipients": ({"receiver_by_role": "Accounts User"},),
    },
)


def provision():
    return provision_notifications(NOTIFICATIONS)
