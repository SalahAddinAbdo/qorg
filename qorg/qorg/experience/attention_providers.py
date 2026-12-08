from __future__ import annotations

import frappe
from frappe.utils import getdate, nowdate, strip_html

from qorg.qorg.experience.attention import register_provider
from qorg.qorg.experience.context import candidate_limit, document_company_keys, employee_company_map, project_company_map


@register_provider(key="todo", label="Assigned Work", default_limit=8)
def todo_provider(context: dict) -> list[dict]:
    if not frappe.db.exists("DocType", "ToDo") or not frappe.has_permission("ToDo", "read"):
        return []
    rows = frappe.get_list(
        "ToDo",
        filters={"allocated_to": context["user"], "status": "Open"},
        fields=["name", "description", "date", "reference_type", "reference_name"],
        order_by="date asc, modified desc",
        limit_page_length=candidate_limit(context["limit"]),
    )
    today = getdate(nowdate())
    allowed = document_company_keys(rows, doctype_field="reference_type", name_field="reference_name", company=context.get("company"))
    output = []
    for row in rows:
        due = getdate(row.date) if row.date else None
        route = ["List", "ToDo", "List"]
        reference = row.reference_type and row.reference_name
        if context.get("company") and reference and (row.reference_type, row.reference_name) not in allowed:
            continue
        if reference and frappe.has_permission(row.reference_type, "read", doc=row.reference_name):
            route = ["Form", row.reference_type, row.reference_name]
        output.append({
            "key": row.name,
            "label": strip_html(row.description or row.reference_name or row.name),
            "due_date": row.date,
            "severity": "overdue" if due and due < today else "pending",
            "route": route,
        })
    return output


@register_provider(key="workflow", label="Workflow Approvals", default_limit=8)
def workflow_provider(context: dict) -> list[dict]:
    if not frappe.db.exists("DocType", "Workflow Action") or not frappe.has_permission("Workflow Action", "read"):
        return []
    meta = frappe.get_meta("Workflow Action")
    fields = {field.fieldname for field in meta.fields}
    required = {"reference_doctype", "reference_name", "status"}
    if not required.issubset(fields):
        return []
    filters = {"status": "Open"}
    if "user" in fields:
        filters["user"] = context["user"]
    requested = ["name", "reference_doctype", "reference_name", "status", "modified"]
    if "workflow_state" in fields:
        requested.append("workflow_state")
    rows = frappe.get_list("Workflow Action", filters=filters, fields=requested, order_by="modified asc", limit_page_length=candidate_limit(context["limit"]))
    allowed = document_company_keys(rows, doctype_field="reference_doctype", name_field="reference_name", company=context.get("company"))
    output = []
    for row in rows:
        if not row.reference_doctype or not row.reference_name:
            continue
        if not frappe.has_permission(row.reference_doctype, "read", doc=row.reference_name):
            continue
        if context.get("company") and (row.reference_doctype, row.reference_name) not in allowed:
            continue
        output.append({
            "key": row.name,
            "label": f"{frappe._(row.reference_doctype)}: {row.reference_name}",
            "description": row.get("workflow_state") or "",
            "severity": "pending",
            "route": ["Form", row.reference_doctype, row.reference_name],
        })
    return output


@register_provider(key="budget_alerts", label="Budget Alerts", feature_key="budget_control", default_limit=6)
def budget_alert_provider(context: dict) -> list[dict]:
    doctype = "Budget Alert Log"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"): return []
    rows = frappe.get_list(doctype, filters={"delivery_status": ["in", ["Pending", "Failed"]]}, fields=["name", "budget_line", "new_status", "utilization", "delivery_status", "modified"], order_by="modified desc", limit_page_length=candidate_limit(context["limit"]))
    line_names = [row.budget_line for row in rows if row.budget_line]
    lines = frappe.get_list("Budget Line", filters={"name": ["in", line_names]}, fields=["name", "project"], limit_page_length=len(line_names)) if line_names else []
    projects = project_company_map(row.project for row in lines)
    line_company = {row.name: projects.get(row.project) for row in lines}
    output = []
    for row in rows:
        if context.get("company") and line_company.get(row.budget_line) != context["company"]: continue
        status = (row.new_status or "").lower()
        severity = "critical" if status in {"exceeded", "blocked", "critical"} or float(row.utilization or 0) >= 100 else "pending"
        output.append({"key": row.name, "label": f"{frappe._('Budget Line')}: {row.budget_line}", "description": f"{row.new_status or row.delivery_status} · {row.utilization or 0}%", "severity": severity, "route": ["Form", doctype, row.name]})
    return output[: context["limit"]]

@register_provider(key="project_deliverables", label="Project Deliverables", default_limit=8)
def project_deliverable_provider(context: dict) -> list[dict]:
    doctype = "Project Compliance Deliverable"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    today = getdate(nowdate())
    terminal = ["Approved", "Waived", "Rejected", "Cancelled"]
    filters = {"status": ["not in", terminal], "submission_due_date": ["is", "set"]}
    rows = frappe.get_list(doctype, filters=filters, fields=["name", "deliverable_title", "priority", "submission_due_date", "status", "project"], order_by="submission_due_date asc", limit_page_length=candidate_limit(context["limit"]))
    companies = project_company_map(row.project for row in rows)
    output = []
    for row in rows:
        if context.get("company") and companies.get(row.project) != context["company"]: continue
        due = getdate(row.submission_due_date)
        severity = "overdue" if due < today else ("critical" if row.priority == "Critical" else "pending")
        output.append({"key": row.name, "label": row.deliverable_title or row.name, "description": row.status, "severity": severity, "due_date": row.submission_due_date, "route": ["Form", doctype, row.name]})
    return output


@register_provider(key="project_activities", label="Project Activities", default_limit=8)
def project_activity_provider(context: dict) -> list[dict]:
    doctype = "Project Workplan Activity"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    today = getdate(nowdate())
    terminal = ["Completed", "Cancelled", "Inactive"]
    filters = {"status": ["not in", terminal], "planned_end_date": ["is", "set"]}
    rows = frappe.get_list(doctype, filters=filters, fields=["name", "activity_name", "planned_end_date", "status", "project"], order_by="planned_end_date asc", limit_page_length=candidate_limit(context["limit"]))
    companies = project_company_map(row.project for row in rows)
    return [{"key": row.name, "label": row.activity_name or row.name, "description": row.status, "severity": "overdue" if getdate(row.planned_end_date) < today else ("critical" if row.status == "Delayed" else "pending"), "due_date": row.planned_end_date, "route": ["Form", doctype, row.name]} for row in rows if not context.get("company") or companies.get(row.project) == context["company"]][: context["limit"]]


@register_provider(key="evaluation_assignments", label="Evaluation Assignments", default_limit=8)
def evaluation_assignment_provider(context: dict) -> list[dict]:
    doctype = "Evaluation Assignment"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    today = getdate(nowdate())
    filters = {"reviewer_user": context["user"], "status": ["in", ["Assigned", "In Progress"]]}
    rows = frappe.get_list(doctype, filters=filters, fields=["name", "employee", "employee_name", "evaluation_source", "due_date", "status"], order_by="due_date asc", limit_page_length=candidate_limit(context["limit"]))
    companies = employee_company_map(row.employee for row in rows)
    return [{"key": row.name, "label": row.employee_name or row.name, "description": row.evaluation_source or row.status, "severity": "overdue" if row.due_date and getdate(row.due_date) < today else "pending", "due_date": row.due_date, "route": ["Form", doctype, row.name]} for row in rows if not context.get("company") or companies.get(row.employee) == context["company"]][: context["limit"]]
