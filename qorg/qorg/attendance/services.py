from __future__ import annotations

from math import asin, cos, radians, sin, sqrt

import frappe
from frappe import _
from frappe.utils import add_days, cint, flt, get_datetime, getdate, now_datetime, today


class AttendancePolicyError(frappe.ValidationError):
    code = "ATTENDANCE_POLICY_ERROR"

    @classmethod
    def translated_title(cls):
        return _("Attendance unavailable")


class ActiveShiftRequiredError(AttendancePolicyError):
    code = "ACTIVE_SHIFT_REQUIRED"

    @classmethod
    def translated_title(cls):
        return _("Active shift required")


class LocationValidationError(AttendancePolicyError):
    code = "LOCATION_VALIDATION_FAILED"

    @classmethod
    def translated_title(cls):
        return _("Attendance location not authorized")


def _throw_policy(message, error_type):
    frappe.throw(message, error_type, title=error_type.translated_title())


def _hr_setting(fieldname, default=None):
    value = frappe.db.get_single_value("HR Settings", fieldname)
    return default if value in (None, "") else value


def web_attendance_enabled():
    return bool(cint(_hr_setting("qorg_enable_web_attendance", 0)))


def cooldown_seconds():
    return max(0, min(cint(_hr_setting("qorg_attendance_cooldown_seconds", 180)), 3600))


def require_active_shift_for_checkin():
    # Fail closed to the declared HR Settings default when migration has not
    # yet created the Custom Field or the Single value is still blank.
    return bool(cint(_hr_setting("qorg_require_active_shift_for_checkin", 1)))


def _shift_type_is_active(shift_type):
    meta = frappe.get_meta("Shift Type")
    fields = ["name"]
    if meta.has_field("disabled"):
        fields.append("disabled")
    if meta.has_field("status"):
        fields.append("status")
    row = frappe.db.get_value("Shift Type", shift_type, fields, as_dict=True)
    if not row:
        return False
    if "disabled" in fields and cint(row.get("disabled")):
        return False
    if "status" in fields and (row.get("status") or "").strip().lower() in {
        "disabled", "inactive", "cancelled", "canceled",
    }:
        return False
    return True


def active_shift_assignment(employee, at_datetime):
    at_datetime = get_datetime(at_datetime or now_datetime())
    attendance_date = getdate(at_datetime)
    meta = frappe.get_meta("Shift Assignment")
    # Fetch submitted assignments starting on/before the attendance date.
    # Apply the open-ended end-date condition in Python because this remains
    # compatible across supported Frappe query-builder releases.
    filters = {
        "employee": employee,
        "docstatus": 1,
        "start_date": ["<=", attendance_date],
    }
    fields = ["name", "shift_type", "start_date", "end_date"]
    if meta.has_field("status"):
        fields.append("status")
    assignments = frappe.get_all(
        "Shift Assignment",
        filters=filters,
        fields=fields,
        order_by="start_date desc, creation desc",
    )
    for assignment in assignments:
        end_date = assignment.get("end_date")
        if end_date and getdate(end_date) < attendance_date:
            continue
        if "status" in fields and (assignment.get("status") or "").strip().lower() in {
            "cancelled", "canceled",
        }:
            continue
        if assignment.get("shift_type") and _shift_type_is_active(assignment.shift_type):
            return assignment
    return None


def active_shift_readiness(employee, at_datetime=None):
    if not require_active_shift_for_checkin() or active_shift_assignment(employee, at_datetime or now_datetime()):
        return {"allowed": True}
    return {
        "allowed": False,
        "code": ActiveShiftRequiredError.code,
        "title": ActiveShiftRequiredError.translated_title(),
        "message": _("No submitted active Shift Assignment covers the current server date and time."),
    }

def validate_active_shift_for_checkin(doc):
    if not doc.get("employee") or not doc.get("time"):
        return
    readiness = active_shift_readiness(doc.employee, doc.time)
    if not readiness["allowed"]:
        _throw_policy(readiness["message"], ActiveShiftRequiredError)




def employee_for_user(user=None):
    user = user or frappe.session.user
    if not user or user == "Guest":
        frappe.throw(_("Please sign in to continue."), frappe.PermissionError)
    rows = frappe.get_all(
        "Employee",
        filters={"user_id": user, "status": "Active"},
        fields=["name", "employee_name", "company", "department", "designation", "branch", "default_shift", "image"],
        limit_page_length=2,
    )
    if len(rows) != 1:
        frappe.throw(_("Exactly one active Employee must be linked to the current user."), frappe.ValidationError)
    return rows[0]


def distance_m(lat1, lon1, lat2, lon2):
    radius = 6371000.0
    p1, p2 = radians(lat1), radians(lat2)
    dp, dl = radians(lat2 - lat1), radians(lon2 - lon1)
    value = sin(dp / 2) ** 2 + cos(p1) * cos(p2) * sin(dl / 2) ** 2
    return 2 * radius * asin(sqrt(value))


def _active_shift_assignment_locations(employee, at_date):
    """Return every active Shift Assignment location for the date.

    This is an authorization input only. It does not choose the HRMS shift,
    alter assignments, or write Employee Checkin shift fields.
    """
    meta = frappe.get_meta("Shift Assignment")
    if not meta.has_field("shift_location"):
        return []
    fields = ["name", "shift_location", "start_date", "end_date"]
    filters = {
        "employee": employee,
        "docstatus": 1,
        "start_date": ["<=", at_date],
    }
    if meta.has_field("status"):
        filters["status"] = "Active"
    rows = frappe.get_all(
        "Shift Assignment",
        filters=filters,
        fields=fields,
        or_filters=[["end_date", ">=", at_date], ["end_date", "is", "not set"]],
        order_by="start_date desc, modified desc",
        limit_page_length=0,
    )
    names = []
    for row in rows:
        if row.end_date and getdate(row.end_date) < at_date:
            continue
        if row.shift_location and row.shift_location not in names:
            names.append(row.shift_location)
    return names


def _active_employee_locations(employee, at_date):
    """Return active date-effective employee locations.

    Primary Location controls display/reporting order only. It never disables
    another active location or a location from Shift Assignment.
    """
    doc = frappe.get_doc("Employee", employee)
    primary = []
    additional = []
    for row in doc.get("qorg_allowed_attendance_locations") or []:
        if not row.active:
            continue
        if row.effective_from and getdate(row.effective_from) > at_date:
            continue
        if row.effective_to and getdate(row.effective_to) < at_date:
            continue
        if not row.shift_location:
            continue
        target = primary if row.is_primary_location else additional
        if row.shift_location not in target:
            target.append(row.shift_location)
    return primary + additional


def active_location_names(employee, at_date=None):
    """Union active assignment locations and employee-authorized locations."""
    at_date = getdate(at_date or today())
    employee_locations = _active_employee_locations(employee, at_date)
    assignment_locations = _active_shift_assignment_locations(employee, at_date)
    names = []
    # Primary employee location is first for display only; geofence acceptance
    # always evaluates every location and selects the nearest valid candidate.
    for name in employee_locations + assignment_locations:
        if name and name not in names:
            names.append(name)
    return names

def active_locations(employee, at_date=None):
    names = active_location_names(employee, at_date)
    if not names:
        return []
    meta = frappe.get_meta("Shift Location")
    fields = ["name", "location_name", "latitude", "longitude", "checkin_radius"]
    if meta.has_field("qorg_maximum_location_accuracy"):
        fields.append("qorg_maximum_location_accuracy")
    rows = frappe.get_all(
        "Shift Location",
        filters={"name": ["in", names]},
        fields=fields,
        limit_page_length=0,
    )
    order = {name: index for index, name in enumerate(names)}
    return sorted(rows, key=lambda row: order.get(row.name, 999))


def validate_location(employee, latitude, longitude, accuracy, at_datetime=None):
    latitude, longitude, accuracy = flt(latitude), flt(longitude), flt(accuracy)
    if not -90 <= latitude <= 90 or not -180 <= longitude <= 180 or (latitude == 0 and longitude == 0):
        _throw_policy(_("A valid geographic location is required."), LocationValidationError)
    if accuracy <= 0:
        _throw_policy(_("Location accuracy could not be determined."), LocationValidationError)

    at_datetime = get_datetime(at_datetime or now_datetime())
    candidates = []
    for location in active_locations(employee, at_datetime.date()):
        if location.latitude is None or location.longitude is None:
            continue
        maximum = flt(location.get("qorg_maximum_location_accuracy") or _hr_setting("qorg_default_location_accuracy", 100))
        radius = flt(location.checkin_radius)
        distance = distance_m(latitude, longitude, flt(location.latitude), flt(location.longitude))
        candidates.append((distance, location, maximum, radius))

    if not candidates:
        _throw_policy(_("No active attendance location with coordinates is configured for this employee."), LocationValidationError)
    configured = [item for item in candidates if item[2] > 0 and item[3] > 0]
    if not configured:
        _throw_policy(_("No active attendance location has a valid radius and GPS accuracy policy."), LocationValidationError)
    accurate = [item for item in configured if accuracy <= item[2]]
    if not accurate:
        strictest = min(item[2] for item in configured)
        _throw_policy(
            _("GPS accuracy is {0} m; {1} m or better is required.").format(
                round(accuracy, 1), round(strictest, 1)
            ),
            LocationValidationError,
        )
    valid = [item for item in accurate if item[0] <= item[3]]
    if not valid:
        nearest = min(accurate, key=lambda item: item[0])
        distance, location, maximum, radius = nearest
        _throw_policy(
            _("No authorized attendance location is within range. Nearest is {0} at {1} m (allowed {2} m).").format(
                location.location_name or location.name, round(distance), round(radius)
            ),
            LocationValidationError,
        )
    distance, location, maximum, radius = min(valid, key=lambda item: item[0])
    return frappe._dict(
        location=location.name,
        location_name=location.location_name or location.name,
        distance=distance,
        accuracy=accuracy,
    )


def latest_logs(employee, limit=20, from_date=None):
    filters = {"employee": employee}
    if from_date:
        filters["time"] = [">=", get_datetime(f"{getdate(from_date)} 00:00:00")]
    return frappe.get_all(
        "Employee Checkin",
        filters=filters,
        fields=["name", "log_type", "time", "shift", "offshift", "qorg_attendance_location", "qorg_location_validation"],
        order_by="time desc",
        limit_page_length=max(1, min(cint(limit), 50)),
    )


def recent_attendance_logs(employee, days=7, limit=14):
    days = max(1, min(cint(days), 31))
    limit = max(1, min(cint(limit), 50))
    return latest_logs(employee, limit=limit, from_date=add_days(today(), -(days - 1)))


def next_log_type(employee, at_datetime=None):
    """Choose IN/OUT within the HRMS-resolved shift window when available."""
    at_datetime = get_datetime(at_datetime or now_datetime())
    filters = {"employee": employee, "time": ["<=", at_datetime]}
    try:
        from hrms.hr.doctype.shift_assignment.shift_assignment import (
            get_actual_start_end_datetime_of_shift,
        )

        timings = get_actual_start_end_datetime_of_shift(employee, at_datetime, True)
    except (ImportError, AttributeError):
        timings = None
    if timings:
        filters["time"] = ["between", [timings.actual_start, timings.actual_end]]
    else:
        filters["time"] = ["between", [get_datetime(f"{at_datetime.date()} 00:00:00"), at_datetime]]
    row = frappe.get_all(
        "Employee Checkin",
        filters=filters,
        fields=["log_type", "time"],
        order_by="time desc",
        limit_page_length=1,
    )
    return "OUT" if row and row[0].log_type == "IN" else "IN"

def _effective_window(row):
    start = getdate(row.effective_from) if row.effective_from else getdate("1900-01-01")
    end = getdate(row.effective_to) if row.effective_to else getdate("2999-12-31")
    return start, end


def _windows_overlap(left, right):
    left_start, left_end = _effective_window(left)
    right_start, right_end = _effective_window(right)
    return max(left_start, right_start) <= min(left_end, right_end)


def validate_employee_locations(doc, method=None):
    active_rows = [row for row in (doc.get("qorg_allowed_attendance_locations") or []) if row.active]
    for row in active_rows:
        if row.effective_from and row.effective_to and getdate(row.effective_to) < getdate(row.effective_from):
            frappe.throw(_("Attendance location Effective To cannot be before Effective From."))
        if row.is_primary_location and not row.active:
            frappe.throw(_("A primary attendance location must be active."))

    # The same location may be authorized again in a later, non-overlapping
    # transfer period. Overlapping duplicate authorization is rejected.
    for index, left in enumerate(active_rows):
        for right in active_rows[index + 1 :]:
            if left.shift_location == right.shift_location and _windows_overlap(left, right):
                frappe.throw(_("Attendance location {0} has overlapping active periods.").format(left.shift_location))

    primaries = [row for row in active_rows if row.is_primary_location]
    for index, left in enumerate(primaries):
        for right in primaries[index + 1 :]:
            if _windows_overlap(left, right):
                frappe.throw(_("Only one primary attendance location may be active for the same period."))

def validate_hr_settings(doc, method=None):
    if cint(doc.qorg_enable_web_attendance) and not cint(doc.allow_geolocation_tracking):
        frappe.throw(_("Allow Geolocation Tracking is required when Secure Web Attendance is enabled."))
    if cint(doc.qorg_attendance_cooldown_seconds) < 0:
        frappe.throw(_("Minimum Seconds Between Check-ins cannot be negative."))
    if flt(doc.qorg_default_location_accuracy) <= 0:
        frappe.throw(_("Default Maximum GPS Accuracy must be greater than zero."))
    if flt(doc.qorg_timesheet_variance_tolerance) < 0:
        frappe.throw(_("Timesheet Variance Tolerance cannot be negative."))
    if cint(doc.qorg_require_timesheet_supervisor_certification) and not cint(doc.qorg_require_timesheet_employee_certification):
        frappe.throw(_("Employee certification must be required when supervisor certification is required."))


def validate_shift_location(doc, method=None):
    # Preserve standard HRMS behavior when geofencing is not configured.
    # Validation becomes strict only after a positive Check-in Radius is set.
    radius = flt(doc.checkin_radius)
    if radius < 0:
        frappe.throw(_("Check-in Radius cannot be negative."))
    if radius == 0:
        return
    maximum = flt(doc.qorg_maximum_location_accuracy or _hr_setting("qorg_default_location_accuracy", 100))
    if maximum <= 0:
        frappe.throw(_("Maximum GPS Accuracy must be greater than zero."))
    if doc.latitude is None or doc.longitude is None:
        frappe.throw(_("Latitude and Longitude are required when Check-in Radius is enabled."))
