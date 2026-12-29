import frappe
from frappe import _
from frappe.utils import cint

from qorg.qorg.employee_mobility.notify_setup import provision_notifications, repair_default_trigger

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
        "message": "<p>{{ _('The vehicle trip has exceeded its configured return grace period.') }}</p>",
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


LEGACY_TRIGGERS = {
    "Unsafe Vehicle": {"event":"Value Change", "value_changed":"result", "condition":"doc.result == 'Unsafe'"},
    "Low Rating": {"event":"Value Change", "value_changed":"follow_up_required", "condition":"doc.follow_up_required == 1"},
    "Vehicle Assignment": {"event":"Value Change", "value_changed":"vehicle", "condition":"doc.vehicle and doc.driver"},
}


LEGACY_OVERDUE_MESSAGE = "<p>{{ _('The vehicle trip is at least 10 minutes beyond its planned return time.') }}</p>"


def return_grace_minutes(value):
    # Frappe v16's native Minutes After scheduler enforces a minimum of ten.
    # Older configuration values are tolerated during migration.
    return max(10, cint(value))


def sync_return_grace(value, *, warn=False):
    name = "Trip Overdue"
    if not frappe.db.exists("Notification", name):
        return "missing"
    notification = frappe.db.get_value("Notification", name,
        ["module", "is_standard", "document_type", "event", "datetime_changed",
         "minutes_offset", "message"], as_dict=True)
    if (not notification or notification.module != "QOrg" or cint(notification.is_standard)
        or notification.document_type != "Vehicle Trip" or notification.event != "Minutes After"
        or notification.datetime_changed != "planned_return"):
        if warn:
            frappe.msgprint(_("The Trip Overdue notification has been customized outside the managed schedule. Its timing was not changed."))
        return "customized"
    changes = {}
    minutes = return_grace_minutes(value)
    if cint(notification.minutes_offset) != minutes:
        changes["minutes_offset"] = minutes
    if notification.message == LEGACY_OVERDUE_MESSAGE:
        changes["message"] = next(spec["message"] for spec in NOTICES if spec["name"] == name)
    if changes:
        # Restrict the update to schedule and the exact obsolete default text.
        # Preserve recipients, custom messages, conditions, enabled state,
        # channel and last scheduler run. Values obey native validation.
        frappe.db.set_value("Notification", name, changes)
        frappe.clear_document_cache("Notification", name)
        return "updated"
    return "unchanged"


def provision():
    configured = frappe.get_single("Fleet Settings").return_grace_minutes
    minutes = return_grace_minutes(configured)
    if cint(configured) < 10:
        frappe.db.set_single_value("Fleet Settings", "return_grace_minutes", minutes)
        frappe.clear_document_cache("Fleet Settings", "Fleet Settings")
    result = provision_notifications(tuple(
        dict(spec, minutes_offset=minutes) if spec["name"] == "Trip Overdue" else spec
        for spec in NOTICES))
    for spec in NOTICES:
        if spec["name"] in LEGACY_TRIGGERS:
            result.append({"name": spec["name"] + " trigger",
                           "status": repair_default_trigger(spec, LEGACY_TRIGGERS[spec["name"]])})
    result.append({"name": "Trip Overdue timing", "status": sync_return_grace(minutes)})
    return result
