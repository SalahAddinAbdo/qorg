"""Permission-aware operational overview for the enhanced Project form."""
from __future__ import annotations

from collections import Counter
import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, today


def _require_project(project):
    if not project or not frappe.db.exists("Project", project):
        frappe.throw(_("Project {0} does not exist.").format(project or ""), frappe.DoesNotExistError)
    if not frappe.has_permission("Project", "read", project):
        frappe.throw(_("You are not permitted to read Project {0}.").format(project), frappe.PermissionError)


def _readable(doctype):
    return bool(frappe.db.exists("DocType", doctype) and frappe.has_permission(doctype, "read"))


def _count(doctype, filters):
    if not _readable(doctype):
        return None
    rows = frappe.get_list(doctype, filters=filters, fields=["count(name) as count"])
    return cint(rows[0].get("count")) if rows else 0


@frappe.whitelist()
def get_project_operational_summary(project):
    _require_project(project)
    summary = {"project": project, "sections": {}}

    if _readable("Task"):
        tasks = frappe.get_list(
            "Task", filters={"project": project},
            fields=["status", "progress", "exp_end_date", "custom_assign_to", "is_group"],
            limit_page_length=10000,
        )
        leaves = [row for row in tasks if not cint(row.is_group)]
        statuses = Counter(row.status or "Not Set" for row in leaves)
        overdue = sum(1 for row in leaves if row.exp_end_date and getdate(row.exp_end_date) < getdate(today()) and row.status not in {"Completed", "Cancelled"})
        summary["sections"]["tasks"] = {
            "total": len(leaves), "completed": statuses.get("Completed", 0),
            "overdue": overdue, "unassigned": sum(1 for row in leaves if not row.custom_assign_to),
            "average_progress": flt(sum(flt(row.progress) for row in leaves) / len(leaves), 2) if leaves else 0,
            "by_status": dict(statuses),
        }

    if _readable("Project Workplan Activity"):
        activities = frappe.get_list(
            "Project Workplan Activity", filters={"project": project},
            fields=["status", "activity_health", "monitoring_status", "approved_progress", "weight"],
            limit_page_length=10000,
        )
        total_weight = sum(flt(row.weight) for row in activities)
        weighted = sum(flt(row.approved_progress) * flt(row.weight) for row in activities)
        summary["sections"]["activities"] = {
            "total": len(activities),
            "weighted_progress": flt(weighted / total_weight, 2) if total_weight else 0,
            "critical": sum(1 for row in activities if row.activity_health == "Critical" or row.monitoring_status == "Critical"),
            "delayed": sum(1 for row in activities if row.status == "Delayed" or row.monitoring_status in {"Overdue", "Start Overdue"}),
        }

    if _readable("Project Risk"):
        risks = frappe.get_list(
            "Project Risk", filters={"project": project, "status": ["not in", ["Closed", "Inactive"]]},
            fields=["status", "risk_level", "target_mitigation_date", "next_review_date"], limit_page_length=5000,
        )
        summary["sections"]["risks"] = {
            "open": len(risks), "critical": sum(1 for row in risks if row.risk_level == "Critical"),
            "high": sum(1 for row in risks if row.risk_level == "High"),
            "overdue_actions": sum(1 for row in risks if row.target_mitigation_date and getdate(row.target_mitigation_date) < getdate(today())),
        }

    if _readable("Project Progress Update"):
        updates = frappe.get_list(
            "Project Progress Update", filters={"project": project},
            fields=["name", "status", "period_end_date", "modified"], order_by="period_end_date desc, modified desc", limit_page_length=1,
        )
        summary["sections"]["progress_updates"] = {"count": _count("Project Progress Update", {"project": project}), "latest": updates[0] if updates else None}

    summary["sections"]["changes"] = {"open": _count("Project Change Request", {"project": project, "status": ["not in", ["Approved", "Rejected", "Cancelled"]]})}
    summary["sections"]["closure"] = {"count": _count("Project Closure", {"project": project})}
    return summary
