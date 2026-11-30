"""Project/workload insights for Employee without exposing payroll values."""
from __future__ import annotations
from collections import Counter
import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today


def _require(employee):
    if not employee or not frappe.db.exists("Employee", employee):
        frappe.throw(_("Employee {0} does not exist.").format(employee or ""), frappe.DoesNotExistError)
    if not frappe.has_permission("Employee", "read", employee):
        frappe.throw(_("You are not permitted to read Employee {0}.").format(employee), frappe.PermissionError)


@frappe.whitelist()
def get_employee_project_insights(employee):
    _require(employee)
    result = {"employee": employee, "tasks": [], "projects": [], "funding_plans": []}
    if frappe.has_permission("Task", "read"):
        tasks = frappe.get_list(
            "Task", filters={"custom_assign_to": employee},
            fields=["name", "subject", "project", "status", "priority", "exp_end_date", "progress"],
            order_by="exp_end_date asc, modified desc", limit_page_length=500,
        )
        for row in tasks:
            row["overdue"] = bool(row.exp_end_date and getdate(row.exp_end_date) < getdate(today()) and row.status not in {"Completed", "Cancelled"})
        result["tasks"] = tasks
        statuses = Counter(row.status or "Not Set" for row in tasks)
        result["task_summary"] = {
            "total": len(tasks), "open": sum(v for k, v in statuses.items() if k not in {"Completed", "Cancelled"}),
            "completed": statuses.get("Completed", 0), "overdue": sum(1 for row in tasks if row.overdue),
            "average_progress": flt(sum(flt(row.progress) for row in tasks) / len(tasks), 2) if tasks else 0,
        }
    if frappe.has_permission("Project", "read") and frappe.db.exists("DocType", "Project Core Team Assignment"):
        # Project Core Team Assignment is a child table. It has no standalone
        # permissions, so query rows directly and authorize each Project parent.
        assignments = frappe.get_all(
            "Project Core Team Assignment",
            filters={"employee": employee, "active": 1, "parenttype": "Project", "parentfield": "custom_project_core_team"},
            fields=["parent as project", "project_role", "assignment_start_date", "assignment_end_date"], limit_page_length=500,
        )
        readable = []
        for row in assignments:
            if frappe.has_permission("Project", "read", row.project):
                row["project_name"] = frappe.get_cached_value("Project", row.project, "project_name")
                readable.append(row)
        result["projects"] = readable
    if frappe.db.exists("DocType", "Workforce Funding Plan") and frappe.has_permission("Workforce Funding Plan", "read"):
        result["funding_plans"] = frappe.get_list(
            "Workforce Funding Plan", filters={"employee": employee},
            fields=["name", "status", "effective_from", "effective_to", "allocation_method"],
            order_by="effective_from desc", limit_page_length=100,
        )
    return result
