from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, now_datetime, time_diff_in_seconds

from qorg.qorg.attendance.services import (
    cooldown_seconds,
    employee_for_user,
    latest_logs,
    next_log_type,
    web_attendance_enabled,
    active_shift_readiness,
)


def _ensure_enabled():
    if not web_attendance_enabled():
        frappe.throw(_("Secure web attendance is disabled in HR Settings."), frappe.PermissionError)
    if not frappe.db.get_single_value("HR Settings", "allow_geolocation_tracking"):
        frappe.throw(_("Allow Geolocation Tracking must be enabled in HR Settings."))


@frappe.whitelist()
def dashboard():
    _ensure_enabled()
    employee = employee_for_user()
    logs = latest_logs(employee.name, 20)
    last = logs[0] if logs else None
    cooldown = cooldown_seconds()
    remaining = max(0, cooldown - int(time_diff_in_seconds(now_datetime(), last.time))) if last else 0
    return {
        "employee": employee,
        "next_log_type": next_log_type(employee.name, now_datetime()),
        "logs": logs,
        "remaining_cooldown_seconds": remaining,
        "readiness": active_shift_readiness(employee.name, now_datetime()),
    }


@frappe.whitelist(methods=["POST"])
def submit(latitude=None, longitude=None, accuracy=None, client_request_id=None, client_platform=None):
    _ensure_enabled()
    employee = employee_for_user()
    request_id = (client_request_id or "").strip()[:140]
    if not request_id:
        frappe.throw(_("A request identifier is required."))

    existing = frappe.db.get_value("Employee Checkin", {"qorg_client_request_id": request_id}, "name")
    if existing:
        return {"duplicate": True, "checkin": frappe.get_doc("Employee Checkin", existing).as_dict()}

    # Serialize a user's check-in decision to prevent two concurrent requests
    # from both choosing the same IN/OUT direction.
    frappe.db.sql("select `name` from `tabEmployee` where `name`=%s for update", (employee.name,))
    existing = frappe.db.get_value("Employee Checkin", {"qorg_client_request_id": request_id}, "name")
    if existing:
        return {"duplicate": True, "checkin": frappe.get_doc("Employee Checkin", existing).as_dict()}

    official_time = now_datetime()
    cooldown = cooldown_seconds()
    logs = latest_logs(employee.name, 1)
    if logs and time_diff_in_seconds(official_time, logs[0].time) < cooldown:
        frappe.throw(_("Please wait before recording another attendance activity."))

    doc = frappe.new_doc("Employee Checkin")
    doc.employee = employee.name
    doc.time = official_time
    doc.log_type = next_log_type(employee.name, official_time)
    doc.latitude = flt(latitude)
    doc.longitude = flt(longitude)
    doc.qorg_source = "Web Attendance"
    doc.qorg_location_accuracy = flt(accuracy)
    doc.qorg_location_validation = "Within Range"
    doc.qorg_client_request_id = request_id
    doc.qorg_client_platform = (client_platform or "")[:140]
    # The endpoint authorizes the linked active employee and owns all sensitive
    # values server-side. Portal users do not receive blanket Desk create rights.
    try:
        doc.insert(ignore_permissions=True)
    except frappe.ValidationError as exc:
        message = str(exc)
        frappe.clear_messages()
        shift_error = "Shift Assignment" in message
        return {
            "ok": False,
            "error": {
                "code": "ACTIVE_SHIFT_REQUIRED" if shift_error else "LOCATION_VALIDATION_FAILED",
                "title": _("Active shift required") if shift_error else _("Attendance location not authorized"),
                "message": message,
            },
        }
    return {"ok": True, "duplicate": False, "checkin": doc.as_dict(), "cooldown_seconds": cooldown}
