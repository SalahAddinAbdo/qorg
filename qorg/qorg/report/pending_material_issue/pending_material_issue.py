"""Pending Material Issue: metadata-aware report for ERPNext Material Request."""
import frappe
from qorg.qorg.enterprise_foundation.report_security import company_parent_condition
from frappe import _


def execute(filters=None):
    if not frappe.has_permission("Material Request", "read"):
        frappe.throw(_("Not permitted to view this report."), frappe.PermissionError)

    filters = frappe._dict(filters or {})
    meta = frappe.get_meta("Material Request")
    available = {field.fieldname for field in meta.fields}
    values = {}
    conditions = ["mr.docstatus < 2", "mr.material_request_type = 'Material Issue'"]

    conditions.append(company_parent_condition("Material Request","mr",values,filters))

    if filters.get("company"):
        conditions.append("mr.company = %(company)s")
        values["company"] = filters.company

    project_field = next((f for f in ("project", "custom_project") if f in available), None)
    if filters.get("project"):
        if not project_field:
            frappe.throw(_("Project filtering is not configured on Material Request."), frappe.ValidationError)
        conditions.append(f"mr.`{project_field}` = %(project)s")
        values["project"] = filters.project

    status_field = "custom_issue_status" if "custom_issue_status" in available else None
    if status_field:
        conditions.append("COALESCE(mr.custom_issue_status, 'Not Issued') != 'Fully Issued'")
        if filters.get("status"):
            conditions.append("mr.custom_issue_status = %(status)s")
            values["status"] = filters.status
    elif filters.get("status"):
        frappe.throw(_("Issue status filtering is not configured on Material Request."), frappe.ValidationError)

    date_field = "transaction_date" if "transaction_date" in available else None
    for key, operator in (("from_date", ">="), ("to_date", "<=")):
        if filters.get(key):
            if not date_field:
                frappe.throw(_("Transaction Date is not configured on Material Request."), frappe.ValidationError)
            conditions.append(f"mr.`{date_field}` {operator} %({key})s")
            values[key] = filters[key]

    project_select = f"mr.`{project_field}`" if project_field else "NULL"
    status_select = "mr.custom_issue_status" if status_field else "NULL"
    classification_select = ("mr.custom_issue_usage_type" if "custom_issue_usage_type" in available else "NULL")
    sql = f"""
        SELECT mr.name AS reference, mr.transaction_date AS date,
               {project_select} AS project,
               {classification_select} AS classification,
               {status_select} AS status
        FROM `tabMaterial Request` mr
        WHERE {' AND '.join(conditions)}
        ORDER BY mr.transaction_date DESC, mr.name DESC
    """
    data = frappe.db.sql(sql, values, as_dict=True)
    columns = [
        {"label": _("Reference"), "fieldname": "reference", "fieldtype": "Link", "options": "Material Request", "width": 170},
        {"label": _("Date"), "fieldname": "date", "fieldtype": "Date", "width": 110},
    ]
    if project_field:
        columns.append({"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 160})
    if "custom_issue_usage_type" in available:
        columns.append({"label": _("Classification"), "fieldname": "classification", "width": 150})
    if status_field:
        columns.append({"label": _("Status"), "fieldname": "status", "width": 130})
    summary = [{"label": _("Records"), "value": len(data), "indicator": "Blue"}]
    return columns, data, None, None, summary
