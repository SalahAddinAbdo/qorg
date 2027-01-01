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
        # Open the specific, permission-filtered ToDo instead of the entire ToDo list.
        route = ["Form", "ToDo", row.name]
        reference = row.reference_type and row.reference_name
        if context.get("company") and (not reference or (row.reference_type, row.reference_name) not in allowed):
            continue
        if reference:
            if not frappe.db.exists("DocType", row.reference_type):
                continue
            if not frappe.has_permission(row.reference_type, "read", doc=row.reference_name):
                continue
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
    # Frappe v16 creates open workflow actions for permitted roles; its
    # legacy user column is normally empty. get_list applies the native role
    # permission query. Explicitly assigned actions still remain user scoped.
    assignee_field = next((field for field in ("user", "assigned_to") if field in fields), None)
    requested = ["name", "reference_doctype", "reference_name", "status", "modified"]
    if "workflow_state" in fields:
        requested.append("workflow_state")
    if assignee_field:
        requested.append(assignee_field)
    rows = frappe.get_list("Workflow Action", filters=filters, fields=requested, order_by="modified asc", limit_page_length=candidate_limit(context["limit"]))
    allowed = document_company_keys(rows, doctype_field="reference_doctype", name_field="reference_name", company=context.get("company"))
    output = []
    active_workflows = {}
    for row in rows:
        if not row.reference_doctype or not row.reference_name:
            continue
        if not frappe.db.exists("DocType", row.reference_doctype) or not frappe.db.exists(row.reference_doctype, row.reference_name):
            continue
        if not frappe.has_permission(row.reference_doctype, "read", doc=row.reference_name):
            continue
        if context.get("company") and (row.reference_doctype, row.reference_name) not in allowed:
            continue
        if assignee_field and row.get(assignee_field) and row.get(assignee_field) != context["user"]:
            continue
        from frappe.model.workflow import get_transitions, has_approval_access
        try:
            # Historical open Workflow Actions can outlive a disabled/deleted
            # workflow. Calling get_workflow() for each one raises a user-facing
            # "Workflow not found" message even if the exception is caught.
            if row.reference_doctype not in active_workflows:
                workflow_name = frappe.db.get_value("Workflow", {
                    "document_type": row.reference_doctype, "is_active": 1}, "name")
                active_workflows[row.reference_doctype] = (
                    frappe.get_cached_doc("Workflow", workflow_name) if workflow_name else None)
            workflow = active_workflows[row.reference_doctype]
            if not workflow:
                continue
            doc = frappe.get_doc(row.reference_doctype, row.reference_name)
            if not workflow or (row.get("workflow_state") and doc.get(workflow.workflow_state_field) != row.get("workflow_state")):
                continue
            transitions = get_transitions(doc, workflow=workflow, raise_exception=False)
            if not any(has_approval_access(context["user"], doc, transition) for transition in transitions):
                continue
        except (frappe.DoesNotExistError, frappe.PermissionError, frappe.ValidationError):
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


# Responsibility is not an approval. The source remains the original document.
# Only installed, explicitly supported DocTypes are scanned. Do not scan all
# DocTypes or infer user ownership from unrelated fields.
RESPONSIBILITY_DOCTYPES = (
    "Accountability Case", "Asset Custody", "Asset Incident",
    "Employee Time Permission", "Physical Verification", "Stock Handover",
    "Travel Report", "Trip Feedback", "Vehicle Inspection",
    "Vehicle Request", "Vehicle Trip",
)


@register_provider(key="current_responsibility", label="Documents Under My Responsibility", default_limit=12)
def current_responsibility_provider(context: dict) -> list[dict]:
    """Read-only, permission-filtered current-responsible-user assignments.

    These items must not be presented as actionable workflow approvals.
    """
    user = context.get("user")
    if not user or user == "Guest":
        return []
    company = context.get("company")
    limit = max(1, min(int(context.get("limit") or 12), 50))
    output = []
    for doctype in RESPONSIBILITY_DOCTYPES:
        if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
            continue
        meta = frappe.get_meta(doctype)
        if meta.istable or not meta.has_field("custom_current_responsible_user"):
            continue
        # For company-scoped views, skip types without a verifiable company
        # relation; document_company_keys handles direct and linked relations.
        if company and not any(meta.has_field(f) for f in ("company", "project", "employee")):
            continue
        filters = {"custom_current_responsible_user": user}
        if meta.is_submittable:
            filters["docstatus"] = ["<", 2]
        if meta.has_field("company") and company:
            filters["company"] = company
        rows = frappe.get_list(
            doctype, filters=filters, fields=["name", "modified"],
            order_by="modified desc", limit_page_length=candidate_limit(limit),
        )
        allowed = document_company_keys(
            [{"reference_type": doctype, "reference_name": row.name} for row in rows],
            doctype_field="reference_type", name_field="reference_name", company=company,
        ) if company else None
        for row in rows:
            if allowed is not None and (doctype, row.name) not in allowed:
                continue
            if not frappe.has_permission(doctype, "read", doc=row.name):
                continue
            output.append({
                "key": row.name, "label": f"{frappe._(doctype)}: {row.name}",
                "description": frappe._("Current responsibility; open to review"),
                "severity": "pending", "route": ["Form", doctype, row.name],
            })
            if len(output) >= limit:
                return output
    return output


# Active Workflow metadata is configuration, not business data. All document
# queries below use permission-aware get_list, never get_all.
def _workflow_document_types():
    if not frappe.db.exists("DocType", "Workflow"):
        return []
    rows = frappe.get_all("Workflow", filters={"is_active": 1},
                          fields=["document_type"], limit_page_length=100)
    return list(dict.fromkeys(row.document_type for row in rows if row.document_type))[:24]


def _workflow_documents(context, *, owned=False):
    company = context.get("company")
    user = context["user"]
    result = []
    for doctype in _workflow_document_types():
        if len(result) >= context["limit"]:
            break
        if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
            continue
        meta = frappe.get_meta(doctype)
        if meta.istable or meta.issingle:
            continue
        if owned and not meta.is_submittable:
            continue
        if not owned:
            user_field = next((key for key in ("custom_current_responsible_user",)
                               if meta.has_field(key)), None)
            if not user_field:
                continue
        filters = {"owner": user} if owned else {user_field: user}
        if owned and meta.is_submittable:
            filters["docstatus"] = 0
        elif not owned and meta.is_submittable:
            filters["docstatus"] = ["<", 2]
        if company:
            if not meta.has_field("company"):
                continue
            filters["company"] = company
        try:
            rows = frappe.get_list(doctype, filters=filters, fields=["name"],
                                   order_by="modified desc", limit_page_length=min(5, context["limit"]))
        except Exception:
            frappe.log_error(title="Work document provider", message=frappe.get_traceback())
            continue
        for row in rows:
            result.append({"key": f"{doctype}:{row.name}",
                           "label": f"{doctype}: {row.name}",
                           "description": "My draft" if owned else "Under my responsibility",
                           "severity": "info" if owned else "pending",
                           "route": ["Form", doctype, row.name]})
            if len(result) >= context["limit"]:
                break
    return result


@register_provider(key="workflow_current_user", label="Workflow Documents Awaiting Me", default_limit=8)
def workflow_current_user_provider(context: dict) -> list[dict]:
    return _workflow_documents(context, owned=False)


@register_provider(key="owned_workflow_drafts", label="My Draft Documents", default_limit=8)
def owned_workflow_drafts_provider(context: dict) -> list[dict]:
    return _workflow_documents(context, owned=True)
