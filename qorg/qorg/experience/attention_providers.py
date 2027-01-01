from __future__ import annotations

import frappe
from frappe.utils import getdate, nowdate, strip_html

from qorg.qorg.experience.attention import register_provider
from qorg.qorg.experience.context import candidate_limit, document_company_keys, employee_company_map, project_company_map, readable_fields, permission_safe_list


def _query(context, doctype, **kwargs):
    """Batch reads with stable ordering; complete queues never use preview limits."""
    if not context.get("complete"):
        return frappe.get_list(doctype, **kwargs)
    kwargs.pop("limit_page_length", None)
    order = kwargs.pop("order_by", "modified desc")
    rows, start, size = [], 0, 200
    while True:
        batch = frappe.get_list(doctype, **kwargs, order_by=f"{order}, name asc",
                                limit_start=start, limit_page_length=size)
        rows.extend(batch)
        if len(batch) < size:
            return rows
        start += len(batch)


def _personal(context):
    return context.get("scope") != "management"


def _limit(context, rows):
    return rows if context.get("complete") else rows[:context["limit"]]


def _employee_scope(context):
    # Employee-linked project assignments are not a proxy for document ownership.
    return frappe.get_list("Employee", filters={"user_id": context["user"]},
                           pluck="name", limit_page_length=0)


@register_provider(key="todo", label="Assigned Work", default_limit=8)
def todo_provider(context: dict) -> list[dict]:
    can_read_todos = frappe.db.exists("DocType", "ToDo") and frappe.has_permission("ToDo", "read")
    rows = _query(context,
        "ToDo",
        filters={"status": "Open", **({"allocated_to": context["user"]} if _personal(context) else {})},
        fields=["name", "description", "date", "reference_type", "reference_name", "allocated_to"],
        order_by="date asc, modified desc",
        limit_page_length=candidate_limit(context["limit"]),
    ) if can_read_todos else []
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
            from qorg.qorg.experience.work_scope import RESPONSIBLE, active_workflow, is_open_document
            reference_meta = frappe.get_meta(row.reference_type)
            workflow = active_workflow(row.reference_type)
            # A native ToDo is independent of workflow authority. If the
            # linked document is no longer theirs to process, display the open
            # task itself rather than falsely listing an approved document.
            if reference_meta.has_field(RESPONSIBLE) or workflow:
                reference_doc = frappe.get_doc(row.reference_type, row.reference_name)
                if (is_open_document(reference_doc, workflow)
                        and (not _personal(context) or not reference_meta.has_field(RESPONSIBLE)
                             or reference_doc.get(RESPONSIBLE) == context["user"])):
                    route = ["Form", row.reference_type, row.reference_name]
            else:
                route = ["Form", row.reference_type, row.reference_name]
        output.append({
            "key": row.name,
            "label": strip_html(row.description or row.reference_name or row.name),
            "due_date": row.date,
            "description": row.get("allocated_to") if not _personal(context) else "",
            "assignee": row.get("allocated_to"), "assignment_known": True, "assignment_priority": 1,
            "severity": "overdue" if due and due < today else "pending",
            "route": route,
        })
    # ERPNext Task may be assigned directly through the QOrg employee link,
    # without a native ToDo row. Include that queue as well.
    if frappe.db.exists("DocType", "Task") and frappe.has_permission("Task", "read"):
        from qorg.qorg.experience.work_scope import personal_filters, _open_statuses
        meta = frappe.get_meta("Task")
        task_filters = {"docstatus": 0, "is_group": 0}
        if _personal(context):
            task_filters = personal_filters("Task", task_filters)
        else:
            choices = _open_statuses(meta)
            if choices is not None:
                task_filters["status"] = ["in", choices]
        if task_filters is not None:
            task_fields = ["name", "subject", "status", "exp_end_date"]
            if meta.has_field("custom_user_id"):
                task_fields.append("custom_user_id")
            tasks = _query(context, "Task", filters=task_filters, fields=task_fields,
                           order_by="exp_end_date asc", limit_page_length=candidate_limit(context["limit"]))
            allowed_tasks = document_company_keys(
                [{"reference_type": "Task", "reference_name": row.name} for row in tasks],
                doctype_field="reference_type", name_field="reference_name", company=context.get("company"))
            for row in tasks:
                if ("Task", row.name) not in allowed_tasks:
                    continue
                due = row.get("exp_end_date")
                output.append({"key": "Task:" + row.name, "label": row.subject or row.name,
                               "description": " · ".join(filter(None, [row.get("status"), row.get("custom_user_id") if not _personal(context) else None])),
                               "assignee": row.get("custom_user_id"), "assignment_known": True, "assignment_priority": 2,
                               "due_date": due, "severity": "overdue" if (due and getdate(due) < today) or row.get("status") == "Overdue" else "pending",
                               "route": ["Form", "Task", row.name]})
    return output


@register_provider(key="workflow", label="Workflow Approvals", default_limit=8)
def workflow_provider(context: dict) -> list[dict]:
    if not _personal(context):
        return _workflow_documents(context)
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
    rows = _query(context, "Workflow Action", filters=filters, fields=requested, order_by="modified asc", limit_page_length=candidate_limit(context["limit"]))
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
        if _personal(context) and assignee_field and row.get(assignee_field) and row.get(assignee_field) != context["user"]:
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
            from qorg.qorg.experience.work_scope import RESPONSIBLE, is_open_document
            if not is_open_document(doc, workflow):
                continue
            assignee = doc.get(RESPONSIBLE)
            if _personal(context):
                # Never treat role eligibility as a personal assignment.
                if frappe.get_meta(row.reference_doctype).has_field(RESPONSIBLE):
                    if assignee != context["user"]:
                        continue
                elif not assignee_field or row.get(assignee_field) != context["user"]:
                    continue
                transitions = get_transitions(doc, workflow=workflow, raise_exception=False)
                if not any(has_approval_access(context["user"], doc, transition) for transition in transitions):
                    continue
        except (frappe.DoesNotExistError, frappe.PermissionError, frappe.ValidationError):
            continue
        output.append({
            "key": row.name,
            "label": f"{frappe._(row.reference_doctype)}: {row.reference_name}",
            "description": " · ".join(filter(None, [row.get("workflow_state"), assignee if not _personal(context) else None])),
            "assignee": assignee or (row.get(assignee_field) if assignee_field else None),
            "assignment_known": True, "assignment_priority": 3,
            "severity": "pending",
            "route": ["Form", row.reference_doctype, row.reference_name],
        })
    return output


@register_provider(key="budget_alerts", label="Budget Alerts", feature_key="budget_control", default_limit=6)
def budget_alert_provider(context: dict) -> list[dict]:
    doctype = "Budget Alert Log"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"): return []
    filters = {"delivery_status": ["in", ["Pending", "Failed"]]}
    if _personal(context):
        if not frappe.get_meta(doctype).has_field("custom_current_responsible_user"):
            return []
        filters["custom_current_responsible_user"] = context["user"]
    rows = _query(context, doctype, filters=filters, fields=["name", "budget_line", "new_status", "utilization", "delivery_status", "modified"], order_by="modified desc", limit_page_length=candidate_limit(context["limit"]))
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
    return _limit(context, output)

def _project_assignment_fields(doctype):
    """Only expose assignee fields readable by the current viewer."""
    meta = frappe.get_meta(doctype)
    permitted = readable_fields(doctype)
    return [field for field in ("custom_current_responsible_user", "responsible_employee")
            if meta.has_field(field) and field in permitted]


def _project_employee_users(rows):
    """Resolve employee links in one permission-aware query; no owner fallback."""
    names = sorted({row.get("responsible_employee") for row in rows
                    if row.get("responsible_employee") and not row.get("custom_current_responsible_user")})
    if not names or not frappe.db.exists("DocType", "Employee"):
        return {}
    return {row.get("name"): row.get("user_id") for row in permission_safe_list(
        "Employee", filters={"name": ["in", names]}, fields=["name", "user_id"],
        limit_page_length=len(names))}


def _project_assignment(row, employee_users):
    current = row.get("custom_current_responsible_user")
    if current:
        return {"assignee": current, "assignment_known": True, "assignment_priority": 3}
    employee = row.get("responsible_employee")
    if employee:
        user = employee_users.get(employee)
        # An employee without a visible user link is not genuinely unassigned.
        return {"assignee": user, "assignment_known": bool(user), "assignment_priority": 2 if user else 0}
    known = "responsible_employee" in row or "custom_current_responsible_user" in row
    return {"assignee": None, "assignment_known": known, "assignment_priority": 0}


@register_provider(key="project_deliverables", label="Project Deliverables", default_limit=8)
def project_deliverable_provider(context: dict) -> list[dict]:
    doctype = "Project Compliance Deliverable"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    today = getdate(nowdate())
    terminal = ["Approved", "Waived", "Rejected", "Cancelled"]
    filters = {"status": ["not in", terminal], "submission_due_date": ["is", "set"]}
    if _personal(context):
        if frappe.get_meta(doctype).has_field("custom_current_responsible_user"):
            filters["custom_current_responsible_user"] = context["user"]
        else:
            employees = _employee_scope(context)
            if not employees:
                return []
            filters["responsible_employee"] = ["in", employees]
    filters["docstatus"] = ["!=", 2]
    rows = _query(context, doctype, filters=filters, fields=["name", "deliverable_title", "priority", "submission_due_date", "status", "project"] + _project_assignment_fields(doctype), order_by="submission_due_date asc", limit_page_length=candidate_limit(context["limit"]))
    companies = project_company_map(row.project for row in rows)
    rows = [row for row in rows if not context.get("company") or companies.get(row.project) == context["company"]]
    employees = _project_employee_users(rows)
    output = []
    for row in rows:
        due = getdate(row.submission_due_date)
        severity = "overdue" if due < today else ("critical" if row.priority == "Critical" else "pending")
        output.append({"key": row.name, "label": row.deliverable_title or row.name, "description": row.status, "severity": severity, "due_date": row.submission_due_date, "route": ["Form", doctype, row.name], **_project_assignment(row, employees)})
    return output


@register_provider(key="project_activities", label="Project Activities", default_limit=8)
def project_activity_provider(context: dict) -> list[dict]:
    doctype = "Project Workplan Activity"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    today = getdate(nowdate())
    terminal = ["Completed", "Cancelled", "Inactive"]
    filters = {"status": ["not in", terminal], "planned_end_date": ["is", "set"]}
    if _personal(context):
        if frappe.get_meta(doctype).has_field("custom_current_responsible_user"):
            filters["custom_current_responsible_user"] = context["user"]
        else:
            employees = _employee_scope(context)
            if not employees:
                return []
            filters["responsible_employee"] = ["in", employees]
    filters["docstatus"] = ["!=", 2]
    rows = _query(context, doctype, filters=filters, fields=["name", "activity_name", "planned_end_date", "status", "project"] + _project_assignment_fields(doctype), order_by="planned_end_date asc", limit_page_length=candidate_limit(context["limit"]))
    companies = project_company_map(row.project for row in rows)
    rows = [row for row in rows if not context.get("company") or companies.get(row.project) == context["company"]]
    employees = _project_employee_users(rows)
    return _limit(context, [{"key": row.name, "label": row.activity_name or row.name, "description": row.status, "severity": "overdue" if getdate(row.planned_end_date) < today else ("critical" if row.status == "Delayed" else "pending"), "due_date": row.planned_end_date, "route": ["Form", doctype, row.name], **_project_assignment(row, employees)} for row in rows])


@register_provider(key="evaluation_assignments", label="Evaluation Assignments", default_limit=8)
def evaluation_assignment_provider(context: dict) -> list[dict]:
    doctype = "Evaluation Assignment"
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return []
    today = getdate(nowdate())
    filters = {"status": ["in", ["Assigned", "In Progress"]], "docstatus": ["!=", 2]}
    if _personal(context):
        filters["reviewer_user"] = context["user"]
    rows = _query(context, doctype, filters=filters, fields=["name", "employee", "employee_name", "evaluation_source", "due_date", "status", "reviewer_user"], order_by="due_date asc", limit_page_length=candidate_limit(context["limit"]))
    companies = employee_company_map(row.employee for row in rows)
    return _limit(context, [{"key": row.name, "label": row.employee_name or row.name, "description": row.evaluation_source or row.status, "assignee": row.get("reviewer_user"), "assignment_known": True, "assignment_priority": 2, "severity": "overdue" if row.due_date and getdate(row.due_date) < today else "pending", "due_date": row.due_date, "route": ["Form", doctype, row.name]} for row in rows if not context.get("company") or companies.get(row.employee) == context["company"]])


# Responsibility is not an approval. The source remains the original document.
# Only installed, explicitly supported DocTypes are scanned. Do not scan all
# DocTypes or infer user ownership from unrelated fields.
RESPONSIBILITY_DOCTYPES = (
    "Accountability Case", "Asset Custody", "Asset Incident",
    "Employee Time Permission", "Physical Verification", "Stock Handover",
    "Travel Report", "Trip Feedback", "Vehicle Inspection",
    "Vehicle Request", "Vehicle Trip",
)


def _workflow_document_types():
    if not frappe.db.exists("DocType", "Workflow"):
        return []
    rows = frappe.get_all("Workflow", filters={"is_active": 1}, fields=["document_type"], limit_page_length=0)
    return list(dict.fromkeys(row.document_type for row in rows if row.document_type))


def _responsibility_records(context, doctypes, *, owned=False):
    from qorg.qorg.experience.work_scope import RESPONSIBLE, active_workflow, open_workflow_states, is_open_document, _open_statuses
    user, company = context.get("user"), context.get("company")
    if not user or user == "Guest":
        return []
    result = []
    for doctype in doctypes:
        if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
            continue
        meta = frappe.get_meta(doctype)
        if meta.istable or meta.issingle:
            continue
        permitted_fields = readable_fields(doctype)
        has_assignee = meta.has_field(RESPONSIBLE)
        if not has_assignee and not owned and _personal(context):
            continue
        if owned and not meta.is_submittable:
            continue
        workflow = active_workflow(doctype)
        fields = ["name", "docstatus"]
        filters = {"docstatus": 0}
        if owned and _personal(context):
            filters["owner"] = user
        if has_assignee:
            fields.append(RESPONSIBLE)
            if _personal(context):
                filters[RESPONSIBLE] = user
        elif workflow and _personal(context):
            # Do not infer the assignee of a workflow from its creator.
            continue
        if meta.has_field("status") and "status" in permitted_fields:
            fields.append("status")
        if workflow:
            open_states = open_workflow_states(workflow)
            if not open_states:
                continue
            filters[workflow.workflow_state_field] = ["in", open_states]
            fields.append(workflow.workflow_state_field)
        elif not meta.is_submittable:
            open_statuses = _open_statuses(meta)
            if not open_statuses:
                continue
            filters["status"] = ["in", open_statuses]
        if company and meta.has_field("company"):
            filters["company"] = company
        if company and not any(meta.has_field(f) for f in ("company", "project", "employee")):
            continue
        if not (set(fields) | set(filters)).issubset(permitted_fields):
            continue  # Never query or infer a protected state/assignee.
        rows = _query(context, doctype, filters=filters, fields=list(dict.fromkeys(fields)),
                      order_by="modified desc", limit_page_length=candidate_limit(context["limit"]))
        allowed = document_company_keys(
            [{"reference_type": doctype, "reference_name": row.name} for row in rows],
            doctype_field="reference_type", name_field="reference_name", company=company) if company else None
        for row in rows:
            if allowed is not None and (doctype, row.name) not in allowed:
                continue
            if not is_open_document(row, workflow) or not frappe.has_permission(doctype, "read", doc=row.name):
                continue
            description = row.get(workflow.workflow_state_field) if workflow else row.get("status")
            if not _personal(context):
                description = " · ".join(filter(None, [description, row.get(RESPONSIBLE) or frappe._("Unassigned")]))
            result.append({"key": f"{doctype}:{row.name}", "label": f"{frappe._(doctype)}: {row.name}",
                           "description": description or frappe._("Draft"),
                           "severity": "pending", "assignee": row.get(RESPONSIBLE),
                           "assignment_known": has_assignee, "assignment_priority": 3 if has_assignee else 0,
                           "route": ["Form", doctype, row.name]})
    return _limit(context, result)


@register_provider(key="current_responsibility", label="Documents Under My Responsibility", default_limit=12)
def current_responsibility_provider(context: dict) -> list[dict]:
    # Discover the app's declared responsibility fields, not arbitrary DocTypes.
    # Other active workflow documents retain their separate configured category.
    current_types = list(RESPONSIBILITY_DOCTYPES)
    if frappe.db.exists("DocType", "Custom Field"):
        active = set(_workflow_document_types())
        configured = frappe.get_all("Custom Field", filters={"fieldname": "custom_current_responsible_user"},
                                    pluck="dt", limit_page_length=0)
        current_types.extend(dt for dt in configured if dt not in active and dt not in current_types)
    return _responsibility_records(context, current_types)


def _workflow_documents(context, *, owned=False):
    doctypes = _workflow_document_types()
    if not owned and _personal(context):
        doctypes = [dt for dt in doctypes if dt not in RESPONSIBILITY_DOCTYPES]
    return _responsibility_records(context, doctypes, owned=owned)


@register_provider(key="workflow_current_user", label="Workflow Documents Awaiting Me", default_limit=8)
def workflow_current_user_provider(context: dict) -> list[dict]:
    return _workflow_documents(context, owned=False)


@register_provider(key="owned_workflow_drafts", label="My Draft Documents", default_limit=8)
def owned_workflow_drafts_provider(context: dict) -> list[dict]:
    return _workflow_documents(context, owned=True)


@register_provider(key="shared_review", label="Shared With Me", default_limit=8)
def shared_review_provider(context: dict) -> list[dict]:
    from qorg.qorg.experience.review_queue import review_items
    return review_items(context, "share")


@register_provider(key="mentioned_review", label="Mentions Awaiting My Response", default_limit=8)
def mentioned_review_provider(context: dict) -> list[dict]:
    from qorg.qorg.experience.review_queue import review_items
    return review_items(context, "mention")
