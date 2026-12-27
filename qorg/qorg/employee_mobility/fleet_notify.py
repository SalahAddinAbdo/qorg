from qorg.qorg.employee_mobility.notify_setup import provision_notifications

NOTICES = (
    {
        "name": "Fleet Approval", "doctype": "Vehicle Request", "event": "Value Change",
        "value_changed": "workflow_state", "condition": "doc.workflow_state == 'Supervisor Approval'",
        "subject": "{{ _('Vehicle Request') }} {{ doc.name }}",
        "message": "<p>{{ _('A vehicle request requires review.') }}</p>",
        "recipients": ({"receiver_by_document_field": "custom_current_responsible_user"},),
    },
    {
        "name": "Trip Overdue", "doctype": "Vehicle Trip", "event": "Minutes After",
        "datetime_changed": "planned_return", "minutes_offset": 10,
        "condition": "doc.trip_status in ('Ready', 'In Progress')",
        "subject": "{{ _('Vehicle Trip Overdue') }} {{ doc.name }}",
        "message": "<p>{{ _('The vehicle trip is at least 10 minutes beyond its planned return time.') }}</p>",
        "recipients": ({"receiver_by_role": "Fleet Manager"},),
    },
    {
        "name": "Unsafe Vehicle", "doctype": "Vehicle Inspection", "event": "Submit", "condition": "doc.docstatus == 1 and doc.result == 'Unsafe'",
        "subject": "{{ _('Unsafe Vehicle') }} {{ doc.vehicle }}",
        "message": "<p>{{ _('An unsafe vehicle inspection requires immediate action.') }}</p>",
        "recipients": ({"receiver_by_role": "Fleet Manager"},),
    },
    {
        "name": "Low Rating", "doctype": "Trip Feedback", "event": "Submit", "condition": "doc.docstatus == 1 and doc.follow_up_required == 1",
        "subject": "{{ _('Trip Feedback Alert') }} {{ doc.vehicle_trip }}",
        "message": "<p>{{ _('A trip feedback record requires follow-up.') }}</p>",
        "recipients": ({"receiver_by_role": "Fleet Manager"},),
    },
    {
        "name": "Vehicle Assignment", "doctype": "Vehicle Request", "event": "Value Change", "value_changed": "vehicle",
        "condition": "doc.vehicle and doc.driver", "subject": "{{ _('Vehicle Assigned') }} {{ doc.name }}",
        "message": "<p>{{ _('A vehicle and driver were assigned to the request.') }}</p>",
        "recipients": ({"receiver_by_document_field": "requester_user"}, {"receiver_by_document_field": "custom_current_responsible_user"}, {"receiver_by_role": "Fleet User"}),
    },
    {
        "name": "Feedback Overdue", "doctype": "Trip Feedback", "event": "Days After",
        "date_changed": "feedback_due_date", "days_in_advance": 1,
        "condition": "doc.docstatus == 0 and doc.reviewer_user", "subject": "{{ _('Trip Feedback Overdue') }} {{ doc.vehicle_trip }}",
        "message": "<p>{{ _('Please complete your passenger feedback.') }}</p>",
        "recipients": ({"receiver_by_document_field": "reviewer_user"},),
    },
    {
        "name": "Feedback Request", "doctype": "Trip Feedback", "event": "New",
        "condition": "doc.docstatus == 0", "subject": "{{ _('Trip Feedback Requested') }} {{ doc.vehicle_trip }}",
        "message": "<p>{{ _('Please complete the trip feedback.') }}</p>",
        "recipients": ({"receiver_by_document_field": "reviewer_user"},),
    },
)


def provision():
    return provision_notifications(NOTICES)
