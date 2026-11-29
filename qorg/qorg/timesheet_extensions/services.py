from __future__ import annotations

import calendar
import hashlib
import json
from datetime import timedelta

import frappe
from frappe import _
from frappe.utils import cint, flt, get_datetime, getdate, now_datetime

PROGRAM_CATEGORIES = {"Program Direct", "Program Support"}
NON_WORKING_CATEGORIES = {"Leave", "Holiday"}



def time_allocation_enabled(doc=None):
    enabled = bool(cint(frappe.db.get_single_value("HR Settings", "qorg_enable_time_allocation")))
    return enabled and bool(cint(doc.qorg_apply_time_allocation)) if doc else enabled


def _allocation_fingerprint(doc):
    payload = {
        "employee": doc.employee,
        "period_type": doc.qorg_period_type,
        "rows": [
            {
                "from_time": str(row.from_time or ""),
                "to_time": str(row.to_time or ""),
                "hours": flt(row.hours, 6),
                "activity_type": row.activity_type,
                "project": row.project,
                "task": row.task,
                "category": row.qorg_time_category,
                "classification": row.qorg_cost_classification,
                "branch": row.qorg_branch,
                "donor": row.qorg_funding_source,
                "agreement": row.qorg_funding_agreement,
                "cost_center": row.qorg_cost_center,
            }
            for row in doc.time_logs
        ],
    }
    raw = json.dumps(payload, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _reset_stale_certifications(doc, fingerprint):
    if doc.is_new():
        return
    previous = frappe.db.get_value(
        "Timesheet",
        doc.name,
        ["qorg_certification_fingerprint", "qorg_employee_certified", "qorg_supervisor_certified"],
        as_dict=True,
    )
    if not previous or not previous.qorg_certification_fingerprint:
        return
    if previous.qorg_certification_fingerprint == fingerprint:
        return
    if previous.qorg_employee_certified or previous.qorg_supervisor_certified:
        doc.qorg_employee_certified = 0
        doc.qorg_employee_certified_by = None
        doc.qorg_employee_certified_on = None
        doc.qorg_supervisor_certified = 0
        doc.qorg_supervisor_certified_by = None
        doc.qorg_supervisor_certified_on = None
        frappe.msgprint(_("Time allocation changed. Existing employee and supervisor certifications were reset."))

def _period_bounds(period_type, work_date):
    work_date = getdate(work_date)
    if period_type == "Weekly":
        start = work_date - timedelta(days=work_date.weekday())
        return start, start + timedelta(days=6)
    if period_type == "Semi-Monthly":
        if work_date.day <= 15:
            return work_date.replace(day=1), work_date.replace(day=15)
        return work_date.replace(day=16), work_date.replace(day=calendar.monthrange(work_date.year, work_date.month)[1])
    return work_date.replace(day=1), work_date.replace(day=calendar.monthrange(work_date.year, work_date.month)[1])


def _work_dates(doc):
    return [get_datetime(row.from_time).date() for row in doc.time_logs if row.from_time]


def _attendance_hours(employee, start, end):
    if not employee or not start or not end:
        return 0.0
    value = frappe.db.sql(
        """
        select coalesce(sum(working_hours), 0)
        from `tabAttendance`
        where employee=%s
          and attendance_date between %s and %s
          and docstatus=1
          and status in ('Present', 'Half Day', 'Work From Home')
        """,
        (employee, start, end),
    )[0][0]
    return flt(value, 2)


def _employee_identity(employee):
    if not employee:
        return frappe._dict()
    return frappe.db.get_value("Employee", employee, ["user_id", "reports_to", "branch"], as_dict=True) or frappe._dict()


def _supervisor_users(employee):
    identity = _employee_identity(employee)
    users = set()
    if identity.reports_to:
        manager_user = frappe.db.get_value("Employee", identity.reports_to, "user_id")
        if manager_user:
            users.add(manager_user)
    return users


def _stamp_certifications(doc):
    if doc.is_new():
        previous = None
    else:
        previous = frappe.db.get_value(
            "Timesheet",
            doc.name,
            ["qorg_employee_certified", "qorg_supervisor_certified"],
            as_dict=True,
        )
    previous_employee = cint(previous.qorg_employee_certified) if previous else 0
    previous_supervisor = cint(previous.qorg_supervisor_certified) if previous else 0

    if cint(doc.qorg_employee_certified) and not previous_employee:
        employee_user = _employee_identity(doc.employee).user_id
        if frappe.session.user not in {employee_user, "Administrator"} and not {"HR Manager", "System Manager"}.intersection(frappe.get_roles()):
            frappe.throw(_("Only the employee or an authorized HR administrator may certify employee time."), frappe.PermissionError)
        doc.qorg_employee_certified_by = frappe.session.user
        doc.qorg_employee_certified_on = now_datetime()
    elif not cint(doc.qorg_employee_certified):
        doc.qorg_employee_certified_by = None
        doc.qorg_employee_certified_on = None

    if cint(doc.qorg_supervisor_certified) and not cint(doc.qorg_employee_certified):
        frappe.throw(_("Employee certification is required before supervisor certification."))
    if cint(doc.qorg_supervisor_certified) and not previous_supervisor:
        allowed = _supervisor_users(doc.employee)
        if frappe.session.user not in allowed | {"Administrator"} and not {"HR Manager", "System Manager"}.intersection(frappe.get_roles()):
            frappe.throw(_("Only the employee's supervisor or an authorized HR administrator may provide supervisor certification."), frappe.PermissionError)
        doc.qorg_supervisor_certified_by = frappe.session.user
        doc.qorg_supervisor_certified_on = now_datetime()
    elif not cint(doc.qorg_supervisor_certified):
        doc.qorg_supervisor_certified_by = None
        doc.qorg_supervisor_certified_on = None


def _validate_funding(row, work_date):
    category = row.get("qorg_time_category") or "Program Direct"
    if category in PROGRAM_CATEGORIES and not row.project:
        frappe.throw(_("Row {0}: Project is required for program time.").format(row.idx))

    agreement_name = row.get("qorg_funding_agreement")
    if not agreement_name:
        row.qorg_eligibility_status = "Review Required" if category in PROGRAM_CATEGORIES else ""
        return

    agreement = frappe.db.get_value(
        "Funding Agreement",
        agreement_name,
        ["project", "donor", "status", "eligibility_start_date", "eligibility_end_date"],
        as_dict=True,
    )
    if not agreement or agreement.status not in ("Active", "Closing"):
        frappe.throw(_("Row {0}: Funding Agreement must be Active or Closing.").format(row.idx))
    if agreement.project and row.project and agreement.project != row.project:
        frappe.throw(_("Row {0}: Funding Agreement does not belong to the selected Project.").format(row.idx))
    if row.qorg_funding_source and agreement.donor and row.qorg_funding_source != agreement.donor:
        frappe.throw(_("Row {0}: Donor must match the Funding Agreement donor.").format(row.idx))
    if agreement.eligibility_start_date and work_date < getdate(agreement.eligibility_start_date):
        frappe.throw(_("Row {0}: Time is before the funding eligibility period.").format(row.idx))
    if agreement.eligibility_end_date and work_date > getdate(agreement.eligibility_end_date):
        frappe.throw(_("Row {0}: Time is after the funding eligibility period.").format(row.idx))
    row.qorg_funding_source = row.qorg_funding_source or agreement.donor
    row.qorg_eligibility_status = "Eligible"


def validate_timesheet(doc, method=None):
    if not time_allocation_enabled(doc):
        return
    dates = _work_dates(doc)
    if not dates:
        doc.qorg_period_start = None
        doc.qorg_period_end = None
        doc.qorg_attendance_hours = 0
        doc.qorg_variance_hours = 0
        doc.qorg_unallocated_hours = 0
        doc.qorg_allocation_complete = 0
        return

    period_type = doc.qorg_period_type or "Monthly"
    start, end = _period_bounds(period_type, min(dates))
    if any(date < start or date > end for date in dates):
        frappe.throw(_("All time rows must fall within one {0} reporting period ({1} to {2}).").format(period_type, start, end))
    doc.qorg_period_start, doc.qorg_period_end = start, end

    identity = _employee_identity(doc.employee)
    unallocated = 0.0
    for row in doc.time_logs:
        category = row.get("qorg_time_category") or "Program Direct"
        classification = row.get("qorg_cost_classification") or "Direct"
        row.qorg_is_direct_cost = cint(classification == "Direct")
        row.qorg_branch = row.qorg_branch or identity.branch
        work_date = get_datetime(row.from_time).date() if row.from_time else start
        _validate_funding(row, work_date)
        if category == "Unallocated":
            unallocated += flt(row.hours)
        if category in NON_WORKING_CATEGORIES and classification != "Non-working":
            row.qorg_cost_classification = "Non-working"
            row.qorg_is_direct_cost = 0

    total = flt(doc.total_hours, 2)
    attendance = _attendance_hours(doc.employee, start, end)
    variance = flt(total - attendance, 2) if attendance else 0.0
    doc.qorg_attendance_hours = attendance
    doc.qorg_variance_hours = variance
    doc.qorg_unallocated_hours = flt(unallocated, 2)
    doc.qorg_allocation_complete = cint(bool(doc.time_logs) and unallocated == 0)

    fingerprint = _allocation_fingerprint(doc)
    _reset_stale_certifications(doc, fingerprint)
    if doc.qorg_employee_certified and not doc.qorg_allocation_complete:
        frappe.throw(_("Employee certification requires all hours to be allocated."))
    _stamp_certifications(doc)
    doc.qorg_certification_fingerprint = fingerprint


def before_submit_timesheet(doc, method=None):
    if not time_allocation_enabled(doc):
        return
    validate_timesheet(doc, method)
    tolerance = flt(frappe.db.get_single_value("HR Settings", "qorg_timesheet_variance_tolerance") or 0.25)
    if cint(frappe.db.get_single_value("HR Settings", "qorg_enforce_timesheet_variance")) and abs(flt(doc.qorg_variance_hours)) > tolerance:
        frappe.throw(_("Attendance variance {0} hours exceeds the allowed tolerance of {1} hours.").format(doc.qorg_variance_hours, tolerance))
    if cint(frappe.db.get_single_value("HR Settings", "qorg_require_timesheet_employee_certification")) and not doc.qorg_employee_certified:
        frappe.throw(_("Employee certification is required before submitting the Timesheet."))
    if cint(frappe.db.get_single_value("HR Settings", "qorg_require_timesheet_supervisor_certification")) and not doc.qorg_supervisor_certified:
        frappe.throw(_("Supervisor certification is required before submitting the Timesheet."))
