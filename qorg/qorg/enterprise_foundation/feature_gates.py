from __future__ import annotations

import frappe

from qorg.qorg.enterprise_foundation.effective_settings import is_company_setting_enabled


def document_company(doc) -> str | None:
    company = getattr(doc, "company", None)
    if company:
        return company
    employee = getattr(doc, "employee", None) or getattr(doc, "custodian", None)
    if employee and frappe.db.exists("DocType", "Employee"):
        company = frappe.db.get_value("Employee", employee, "company")
        if company:
            return company
    asset = getattr(doc, "asset", None)
    if asset and frappe.db.exists("DocType", "Asset"):
        return frappe.db.get_value("Asset", asset, "company")
    project = getattr(doc, "project", None)
    if project and frappe.db.exists("DocType", "Project"):
        return frappe.db.get_value("Project", project, "company")
    return None


def company_gate_enabled(doc_or_company, fieldname: str, *, default: bool = False) -> bool:
    company = doc_or_company if isinstance(doc_or_company, str) else document_company(doc_or_company)
    if not company:
        return default
    name = frappe.db.get_value("Company Feature Settings", {"company": company}, "name")
    if not name:
        return default
    value = frappe.db.get_value("Company Feature Settings", name, fieldname)
    if value in (None, ""):
        return default
    if isinstance(value, str):
        return value == "Enabled"
    return bool(value)


def procurement_gate_enabled(doc, child_field: str | None = None) -> bool:
    company = document_company(doc)
    if not company:
        return False
    if not is_company_setting_enabled(
        "enable_procurement_controls",
        company,
        global_doctype="Buying Settings",
        global_fieldname="qorg_enable_extended_procurement",
        default=False,
    ):
        return False
    return not child_field or company_gate_enabled(company, child_field, default=False)
