from __future__ import annotations
import time

import frappe
from frappe import _
from frappe.utils import flt, now_datetime, time_diff_in_seconds

from qorg.qorg.attendance.settings import attendance_settings
from qorg.qorg.attendance.services import (
    AttendancePolicyError,
    active_shift_readiness,
    cooldown_seconds,
    employee_for_user,
    latest_logs,
    recent_attendance_logs,
    next_log_type,
)


def _ensure_enabled(company):
    settings = attendance_settings(company)
    if not settings["web_attendance_enabled"] or settings["mobile_attendance_mode"] == "Disabled":
        frappe.throw(_("Secure web attendance is disabled for this company."), frappe.PermissionError)
    if not settings["allow_geolocation_tracking"]:
        frappe.throw(_("Allow Geolocation Tracking must be enabled in HR Settings."))
    if not settings["require_geolocation"]:
        frappe.throw(_("Secure web attendance requires geolocation for this company."))
    return settings


@frappe.whitelist()
def dashboard():
    employee = employee_for_user()
    _ensure_enabled(employee.company)
    logs = recent_attendance_logs(employee.name, days=7, limit=14)
    last = logs[0] if logs else None
    cooldown = cooldown_seconds(employee.company)
    remaining = max(0, cooldown - int(time_diff_in_seconds(now_datetime(), last.time))) if last else 0
    return {
        "employee": employee,
        "next_log_type": next_log_type(employee.name, now_datetime()),
        "logs": logs,
        "history_days": 7,
        "history_limit": 14,
        "remaining_cooldown_seconds": remaining,
        "server_epoch_ms": int(time.time() * 1000),
        "readiness": active_shift_readiness(employee.name, now_datetime()),
    }


def _existing_checkin(employee, request_id):
    # Request IDs are globally unique, but idempotency is only authorized
    # for the linked employee. Do not reveal another employee's check-in.
    existing = frappe.db.get_value("Employee Checkin", {"qorg_client_request_id": request_id}, ["name", "employee"], as_dict=True)
    if not existing:
        return None
    if existing.employee != employee:
        frappe.throw(_("This request identifier cannot be used."), frappe.PermissionError)
    doc = frappe.get_doc("Employee Checkin", existing.name)
    return {"ok": True, "duplicate": True, "checkin": doc.as_dict()}


@frappe.whitelist(methods=["POST"])
def submit(latitude=None, longitude=None, accuracy=None, client_request_id=None, client_platform=None):
    employee = employee_for_user()
    _ensure_enabled(employee.company)
    request_id = client_request_id.strip() if isinstance(client_request_id, str) else ""
    if not request_id or len(request_id) > 140:
        frappe.throw(_("A request identifier is required."))

    existing = _existing_checkin(employee.name, request_id)
    if existing:
        return existing

    # Serialize a user's check-in decision to prevent two concurrent requests
    # from both choosing the same IN/OUT direction.
    frappe.db.sql("select `name` from `tabEmployee` where `name`=%s for update", (employee.name,))
    existing = _existing_checkin(employee.name, request_id)
    if existing:
        return existing

    official_time = now_datetime()
    cooldown = cooldown_seconds(employee.company)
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
    except AttendancePolicyError as exc:
        frappe.clear_messages()
        return {
            "ok": False,
            "error": {
                "code": exc.code,
                "title": exc.__class__.translated_title(),
                "message": str(exc),
            },
        }
    return {"ok": True, "duplicate": False, "checkin": doc.as_dict(), "cooldown_seconds": cooldown}
