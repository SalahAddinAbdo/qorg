"""Provision Frappe UI islands into the standard Project and Employee layouts."""
import frappe
from qorg.qorg.enterprise_foundation.idempotent_provisioning import create_custom_fields_if_changed

TEMPORARY_FIELDS = (
    "Project-budget_funding_tab",
    "Project-qorg_budget_funding_tab",
    "Project-qorg_finance_tab", "Project-qorg_finance_html",
    "Project-qorg_operations_tab", "Project-qorg_operations_html",
    "Project-qorg_cycles_tab", "Project-qorg_cycles_html",
    "Employee-qorg_project_work_tab", "Employee-qorg_project_work_html",
)


def provision_island_views():
    create_custom_fields_if_changed({
        "Project": [
            {"fieldname":"qorg_project_overview","label":"Operational Overview","fieldtype":"Vue Component","options":"qorg.project_overview","depends_on":"eval:!doc.__islocal","insert_after":"overview_dashboard","is_system_generated":1,"module":"QOrg"},
            {"fieldname":"qorg_project_finance","label":"Budget and Funding","fieldtype":"Vue Component","options":"qorg.project_finance","depends_on":"eval:!doc.__islocal","insert_after":"budgets_html","is_system_generated":1,"module":"QOrg"},
            {"fieldname":"qorg_document_cycles_tab","label":"Document Cycles","fieldtype":"Tab Break","insert_after":"qorg_project_finance","is_system_generated":1,"module":"QOrg"},
            {"fieldname":"qorg_document_cycles","label":"Document Cycles","fieldtype":"Vue Component","options":"qorg.document_cycles","depends_on":"eval:!doc.__islocal","insert_after":"qorg_document_cycles_tab","is_system_generated":1,"module":"QOrg"},
        ],
        "Employee": [
            {"fieldname":"qorg_workload_tab","label":"Projects and Workload","fieldtype":"Tab Break","insert_after":"connections_tab","is_system_generated":1,"module":"QOrg"},
            {"fieldname":"qorg_employee_workload","label":"Projects and Workload","fieldtype":"Vue Component","options":"qorg.employee_workload","depends_on":"eval:!doc.__islocal","insert_after":"qorg_workload_tab","is_system_generated":1,"module":"QOrg"},
        ],
    }, update=True)
    for name in TEMPORARY_FIELDS:
        if frappe.db.exists("Custom Field", name):
            frappe.delete_doc("Custom Field", name, force=True, ignore_permissions=True)
    for fieldname, insert_after in (
        ("budget_control_section", "budgets_tab"),
        ("qorg_budget_control_policy", "budget_control_section"),
        ("budget_control_column", "qorg_budget_control_policy"),
        ("qorg_default_budget_period", "budget_control_column"),
    ):
        name = f"Project-{fieldname}"
        if frappe.db.exists("Custom Field", name):
            frappe.db.set_value("Custom Field", name, "insert_after", insert_after, update_modified=False)
    frappe.clear_cache(doctype="Project")
    frappe.clear_cache(doctype="Employee")
