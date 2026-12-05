from __future__ import annotations

import frappe
from frappe.utils import cint, flt

from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting


def hr_setting(fieldname, default=None):
    value = frappe.db.get_single_value("HR Settings", fieldname)
    return default if value in (None, "") else value


def employee_company(employee):
    return frappe.db.get_value("Employee", employee, "company") if employee else None


def attendance_settings(company=None):
    """Resolve attendance settings without replacing standard HRMS shift behavior.

    Global security and lifecycle switches remain in HR Settings. Company Feature
    Settings supplies only company-scoped web experience and GPS defaults.
    """
    mode = get_company_effective_setting("mobile_attendance_mode", company, default="Disabled") if company else "Disabled"
    accuracy = get_company_effective_setting("minimum_gps_accuracy", company) if company else None
    if accuracy in (None, ""):
        accuracy = hr_setting("qorg_default_location_accuracy", 100)
    return {
        "web_attendance_enabled": bool(cint(hr_setting("qorg_enable_web_attendance", 0))),
        "allow_geolocation_tracking": bool(cint(hr_setting("allow_geolocation_tracking", 0))),
        "require_active_shift": bool(cint(hr_setting("qorg_require_active_shift_for_checkin", 1))),
        "cooldown_seconds": max(0, min(cint(hr_setting("qorg_attendance_cooldown_seconds", 180)), 3600)),
        "mobile_attendance_mode": mode or "Disabled",
        "require_geolocation": bool(cint(get_company_effective_setting("require_geolocation", company, default=1))) if company else True,
        "maximum_gps_accuracy": max(1.0, flt(accuracy or 100)),
    }
