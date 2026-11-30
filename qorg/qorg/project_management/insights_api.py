"""Read-only adapters for Frappe's Project overview/costing islands.

This module deliberately keeps UI concerns out of the finance and task engines.  It
exposes permission-aware, stable payloads that a QOrg island can consume without
copying ERPNext's Project components or changing ERPNext core.
"""
from __future__ import annotations

import json

import frappe
from frappe import _
from frappe.utils import cint, flt

from qorg.qorg.finance_budget_grants.actuals import get_posted_actual
from qorg.qorg.finance_budget_grants.commitments import commitment_snapshot


def _require_project_read(project: str):
    if not project or not frappe.db.exists("Project", project):
        frappe.throw(_("Project {0} does not exist.").format(project or ""), frappe.DoesNotExistError)
    if not frappe.has_permission("Project", "read", project):
        frappe.throw(_("You are not permitted to read Project {0}.").format(project), frappe.PermissionError)


def _can_read(doctype: str) -> bool:
    return bool(frappe.db.exists("DocType", doctype) and frappe.has_permission(doctype, "read"))


def _decode_assignees(value):
    if not value:
        return []
    if isinstance(value, (list, tuple)):
        return [v for v in value if v]
    try:
        decoded = json.loads(value)
        return [v for v in decoded if v] if isinstance(decoded, list) else []
    except (TypeError, ValueError):
        return []


@frappe.whitelist()
def get_project_task_rows(
    project: str,
    assigned_to: str | None = None,
    status: str | None = None,
    priority: str | None = None,
    overdue: int = 0,
    unassigned: int = 0,
    start: int = 0,
    page_length: int = 50,
    txt: str | None = None,
    sort_by: str = "creation",
    sort_order: str = "asc",
):
    """Return Project tasks using QOrg's employee assignment as source of truth.

    ``custom_assign_to`` is the Employee link and ``custom_user_id`` is fetched from
    Employee.user_id. Standard Frappe assignment metadata is returned only as
    supplementary context; it does not replace QOrg's operational assignee.
    """
    _require_project_read(project)
    start = max(cint(start), 0)
    page_length = min(max(cint(page_length), 1), 100)

    filters = {"project": project}
    if status:
        filters["status"] = status
    if priority:
        filters["priority"] = priority
    or_filters = None
    if txt:
        or_filters = {"name": ["like", f"%{txt}%"], "subject": ["like", f"%{txt}%"]}
    if assigned_to:
        # The filter accepts the Employee id. For convenience, a User id is also
        # resolved to its active Employee record.
        employee = assigned_to
        if not frappe.db.exists("Employee", assigned_to):
            employee = frappe.db.get_value(
                "Employee", {"user_id": assigned_to, "status": "Active"}, "name"
            )
        if not employee:
            return {"rows": [], "total": 0, "start": start, "page_length": page_length}
        filters["custom_assign_to"] = employee
    if cint(overdue):
        filters["exp_end_date"] = ["<", frappe.utils.today()]
        if not status:
            filters["status"] = ["not in", ["Completed", "Cancelled"]]
    if cint(unassigned):
        filters["custom_assign_to"] = ["is", "not set"]

    fields = [
        "name", "subject", "status", "priority", "exp_start_date", "exp_end_date",
        "progress", "custom_assign_to", "custom_user_id", "_assign", "is_group",
        "parent_task", "modified",
    ]
    total = len(frappe.get_list("Task", filters=filters, pluck="name", limit_page_length=100000))
    rows = frappe.get_list(
        "Task", filters=filters, or_filters=or_filters, fields=fields,
        order_by=f"{sort_by if sort_by in {'creation','modified','subject','status','priority','exp_start_date','exp_end_date','progress'} else 'creation'} {sort_order if sort_order in {'asc','desc'} else 'asc'}",
        limit_start=start, limit_page_length=page_length,
    )

    employee_ids = [row.custom_assign_to for row in rows if row.custom_assign_to]
    employees = {}
    if employee_ids:
        for employee in frappe.get_all(
            "Employee", filters={"name": ["in", list(dict.fromkeys(employee_ids))]},
            fields=["name", "employee_name", "user_id", "image", "status"],
        ):
            employees[employee.name] = employee

    for row in rows:
        row["assigned_employee"] = employees.get(row.custom_assign_to)
        row["standard_assignee_ids"] = _decode_assignees(row.pop("_assign", None))

    return {"rows": rows, "total": total, "start": start, "page_length": page_length}


@frappe.whitelist()
def get_project_finance_summary(project: str):
    """Return permission-gated Project finance grouped by accounting currency.

    Budget base amounts, GL actuals and commitment ledgers are never silently added
    across currencies. A top-level KPI set is supplied only when exactly one currency
    group exists; otherwise the client must render each currency group separately.
    """
    _require_project_read(project)
    access = {
        "budget_lines": _can_read("Budget Line"),
        "commitments": _can_read("Commitment Ledger"),
        "actuals": _can_read("GL Entry"),
    }
    result = {"project": project, "access": access, "currency": None, "kpis": {}, "currency_groups": [], "budget_lines": []}
    groups = {}

    lines = []
    if access["budget_lines"]:
        lines = frappe.get_list(
            "Budget Line",
            filters={"project": project, "is_group": 0, "status": ["!=", "Inactive"]},
            fields=[
                "name", "budget_line", "name1", "status", "currency", "line_cost",
                "base_currency", "base_amount", "original_approved_amount", "allocation_total",
                "projected_budget_period", "projected_budget", "projected_actual",
                "projected_commitment", "projected_available", "projected_utilization",
                "projection_status", "erpnext_account", "erpnext_budget",
            ],
            order_by="sequence asc, name asc", limit_page_length=5000,
        )
        result["budget_lines"] = lines
        for row in lines:
            currency = row.base_currency or row.currency or ""
            group = groups.setdefault(currency, {"currency": currency, "kpis": {}})
            kpis = group["kpis"]
            approved = flt(row.base_amount) if row.base_currency else flt(row.line_cost)
            kpis["approved_budget"] = flt(kpis.get("approved_budget")) + approved

    if access["commitments"]:
        currencies = frappe.get_list(
            "Commitment Ledger", filters={"project": project, "docstatus": 1},
            pluck="currency", limit_page_length=5000,
        )
        for currency in dict.fromkeys(value for value in currencies if value):
            snapshot = commitment_snapshot(project=project, currency=currency)
            group = groups.setdefault(currency, {"currency": currency, "kpis": {}})
            group["kpis"]["open_commitment"] = flt(snapshot.get("open_commitment"))
            group["commitment_stages"] = {key: value for key, value in snapshot.items() if key != "chains"}

    if access["actuals"]:
        project_company = frappe.db.get_value("Project", project, "company")
        company_currency = frappe.get_cached_value("Company", project_company, "default_currency") if project_company else None
        if company_currency:
            group = groups.setdefault(company_currency, {"currency": company_currency, "kpis": {}})
            group["kpis"]["posted_actual"] = flt(get_posted_actual(project=project, company=project_company))

    for group in groups.values():
        kpis = group["kpis"]
        required = ("approved_budget", "open_commitment", "posted_actual")
        if all(key in kpis for key in required):
            approved = flt(kpis["approved_budget"]); actual = flt(kpis["posted_actual"]); committed = flt(kpis["open_commitment"])
            kpis["available_balance"] = approved - actual - committed
            kpis["utilization_percent"] = ((actual + committed) / approved * 100) if approved else 0
    result["currency_groups"] = sorted(groups.values(), key=lambda item: item["currency"] or "")
    if len(result["currency_groups"]) == 1:
        result["currency"] = result["currency_groups"][0]["currency"]
        result["kpis"] = result["currency_groups"][0]["kpis"]
    return result

@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def search_project_assignees(doctype, txt, searchfield, start, page_len, filters):
    project = (filters or {}).get("project")
    _require_project_read(project)
    if not frappe.has_permission("Employee", "read") or not frappe.has_permission("Task", "read"):
        return []
    employee_names = frappe.get_list(
        "Task", filters={"project": project, "custom_assign_to": ["is", "set"]},
        pluck="custom_assign_to", limit_page_length=10000,
    )
    employee_names = list(dict.fromkeys(employee_names))
    if not employee_names:
        return []
    rows = frappe.get_list(
        "Employee",
        filters={"name": ["in", employee_names], "status": "Active"},
        or_filters={"name": ["like", f"%{txt or ''}%"], "employee_name": ["like", f"%{txt or ''}%"]},
        fields=["name", "employee_name"], order_by="employee_name",
        start=cint(start), page_length=min(max(cint(page_len), 1), 50),
    )
    return [[row.name, row.employee_name] for row in rows]


@frappe.whitelist()
def get_task_employee_profiles(task_names):
    if isinstance(task_names,str):
        task_names=frappe.parse_json(task_names)
    task_names=list(dict.fromkeys(task_names or []))[:100]
    if not task_names or not frappe.has_permission("Task","read"): return {}
    tasks=frappe.get_list("Task",filters={"name":["in",task_names]},fields=["name","custom_assign_to"],limit_page_length=100)
    employee_names=list({x.custom_assign_to for x in tasks if x.custom_assign_to})
    employees={}
    if employee_names and frappe.has_permission("Employee","read"):
        employees={x.name:x for x in frappe.get_list("Employee",filters={"name":["in",employee_names]},fields=["name","employee_name","image","user_id"],limit_page_length=100)}
    return {x.name:employees.get(x.custom_assign_to) for x in tasks}
