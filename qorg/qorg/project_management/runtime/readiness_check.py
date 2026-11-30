"""Runtime readiness checks for Project/Employee enhanced insights."""
from __future__ import annotations
import frappe

REQUIRED_FIELDS = {
    "Project": ("qorg_operations_tab", "qorg_operations_html", "qorg_finance_tab", "qorg_finance_html", "qorg_cycles_tab", "qorg_cycles_html"),
    "Employee": ("qorg_project_work_tab", "qorg_project_work_html"),
    "Task": ("custom_assign_to", "custom_user_id"),
}
REQUIRED_DOCTYPES = (
    "Budget Line", "Budget Period", "Commitment Ledger", "Procurement Process",
    "Project Workplan Activity", "Project Risk", "Project Progress Update",
)

def run():
    findings=[]
    for dt, fields in REQUIRED_FIELDS.items():
        if not frappe.db.exists("DocType", dt):
            findings.append({"severity":"Critical","code":"MISSING_DOCTYPE","doctype":dt})
            continue
        meta=frappe.get_meta(dt)
        for field in fields:
            if not meta.has_field(field): findings.append({"severity":"Critical","code":"MISSING_FIELD","doctype":dt,"field":field})
    for dt in REQUIRED_DOCTYPES:
        if not frappe.db.exists("DocType",dt): findings.append({"severity":"Warning","code":"MISSING_RELATED_DOCTYPE","doctype":dt})
    return {"ok": not any(x["severity"]=="Critical" for x in findings), "findings":findings}
