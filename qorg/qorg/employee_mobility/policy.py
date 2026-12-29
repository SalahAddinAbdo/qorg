from __future__ import annotations

from datetime import timedelta
import json
import frappe
from frappe import _
from frappe.utils import add_days, get_first_day, get_last_day, getdate
from qorg.qorg.employee_mobility.time_scope import non_rejected_draft_condition

SCOPE_FIELDS = ("employee", "employment_type", "department", "branch")
LIMIT_FIELDS = ("max_minutes_request", "max_minutes_day", "max_minutes_week", "max_minutes_month", "max_requests_period")


def employee_context(employee):
    return frappe.db.get_value(
        "Employee", employee,
        ["company", "branch", "department", "employment_type"], as_dict=True,
    ) or frappe._dict()


def policy_period(policy, permission_date):
    day = getdate(permission_date)
    if policy.reset_frequency == "Daily":
        return day, day
    if policy.reset_frequency == "Weekly":
        start = day - timedelta(days=day.weekday())
        return start, start + timedelta(days=6)
    if policy.reset_frequency == "Yearly":
        return day.replace(month=1, day=1), day.replace(month=12, day=31)
    return getdate(get_first_day(day)), getdate(get_last_day(day))


def resolve_policy(doc):
    context = employee_context(doc.employee)
    if not context or context.company!=doc.company:frappe.throw(_("Employee must belong to the permission company."))
    day = getdate(doc.permission_date)
    rows = frappe.get_all(
        "Time Permission Policy",
        filters={
            "docstatus": 1,
            "active": 1,
            "company": doc.company,
            "permission_type": doc.permission_type,
            "effective_from": ["<=", day],
        },
        fields=["*"],
        order_by="priority desc, effective_from desc, name asc",
    )
    matches = []
    for row in rows:
        if row.effective_to and getdate(row.effective_to) < day:
            continue
        actual = {
            "employee": doc.employee,
            "employment_type": context.employment_type,
            "department": context.department,
            "branch": context.branch,
        }
        if any(row.get(field) and row.get(field) != actual[field] for field in SCOPE_FIELDS):
            continue
        specificity = sum(bool(row.get(field)) for field in SCOPE_FIELDS)
        matches.append((specificity, int(row.priority or 0), getdate(row.effective_from), row.name, row))
    if not matches:
        frappe.throw(_("No active Time Permission Policy matches employee {0} on {1}.").format(doc.employee, day))
    matches.sort(key=lambda item: (item[0], item[1], item[2], item[3]), reverse=True)
    if len(matches) > 1 and matches[0][:3] == matches[1][:3]:
        frappe.throw(_("Policies {0} and {1} have equal scope, priority, and effective date.").format(matches[0][3], matches[1][3]))
    return frappe.get_doc("Time Permission Policy", matches[0][3])


def permission_usage(doc, policy):
    period_start, period_end = policy_period(policy, doc.permission_date)
    submitted = frappe.db.sql(
        """select coalesce(sum(requested_minutes), 0), count(name)
        from `tabEmployee Time Permission`
        where employee=%s and permission_type=%s and company=%s and docstatus=1
          and permission_date between %s and %s and name!=%s""",
        (doc.employee, doc.permission_type, doc.company, period_start, period_end, doc.name or ""),
    )[0]
    pending_minutes = 0
    pending_count = 0
    if policy.include_pending:
        pending = frappe.db.sql(
            f"""select coalesce(sum(requested_minutes), 0), count(name)
            from `tabEmployee Time Permission`
            where employee=%s and permission_type=%s and company=%s and docstatus=0 and {non_rejected_draft_condition()}
              and permission_date between %s and %s and name!=%s""",
            (doc.employee, doc.permission_type, doc.company, period_start, period_end, doc.name or ""),
        )[0]
        pending_minutes, pending_count = int(pending[0] or 0), int(pending[1] or 0)
    return frappe._dict(
        period_start=period_start,
        period_end=period_end,
        used_minutes=int(submitted[0] or 0),
        used_count=int(submitted[1] or 0),
        pending_minutes=pending_minutes,
        pending_count=pending_count,
    )


def day_week_month_usage(doc, include_pending=True):
    day = getdate(doc.permission_date)
    week_start = day - timedelta(days=day.weekday())
    ranges = {
        "day": (day, day),
        "week": (week_start, week_start + timedelta(days=6)),
        "month": (getdate(get_first_day(day)), getdate(get_last_day(day))),
    }
    statuses = (0, 1) if include_pending else (1,)
    marks = ",".join(["%s"] * len(statuses))
    totals = {}
    rejection_condition = non_rejected_draft_condition() if include_pending else "1=1"
    for key, (period_start, period_end) in ranges.items():
        params = (doc.employee, doc.permission_type, doc.company, *statuses, period_start, period_end, doc.name or "")
        totals[key] = int(frappe.db.sql(
            f"""select coalesce(sum(requested_minutes), 0)
            from `tabEmployee Time Permission`
            where employee=%s and permission_type=%s and company=%s and docstatus in ({marks}) and {rejection_condition}
              and permission_date between %s and %s and name!=%s""",
            params,
        )[0][0] or 0)
    return frappe._dict(totals)


def evaluate_policy(doc, policy):
    usage = permission_usage(doc, policy)
    periods = day_week_month_usage(doc, bool(policy.include_pending))
    messages = []
    request = int(doc.requested_minutes or 0)
    checks = (
        (policy.max_minutes_request, request, _("per request")),
        (policy.max_minutes_day, periods.day + request, _("per day")),
        (policy.max_minutes_week, periods.week + request, _("per week")),
        (policy.max_minutes_month, periods.month + request, _("per month")),
    )
    for limit, value, label in checks:
        if limit and value > int(limit):
            messages.append(_("Limit {0}: {1} of {2} minutes.").format(label, value, limit))
    request_count = usage.used_count + usage.pending_count + 1
    if policy.max_requests_period and request_count > int(policy.max_requests_period):
        messages.append(_("Request count {0} exceeds period limit {1}.").format(request_count, policy.max_requests_period))
    return usage, messages


def snapshot(policy):
    keys = (
        "name", "reset_frequency", "max_minutes_request", "max_minutes_day", "max_minutes_week",
        "max_minutes_month", "max_requests_period", "include_pending", "allow_carry_forward",
        "carry_forward_minutes", "grace_minutes", "rounding_minutes", "excess_treatment",
        "leave_type", "salary_component", "hourly_rate",
    )
    return json.dumps({key: policy.get(key) for key in keys}, ensure_ascii=False, sort_keys=True, default=str)
