from __future__ import annotations

import frappe
from frappe.utils import parse_version

TARGET_VERSION = "2.3.0"
SIGNALS = {
    "enable_inventory_acceptance_controls": ("Inventory Receipt Verification", "Inventory Release"),
    "enable_asset_custody_controls": ("Asset Custody", "Asset Incident"),
    "enable_transaction_cost_distribution": ("Cost Distribution Rule", "Shared Cost Allocation"),
    "enable_project_results_framework": ("Project Result", "Project Indicator", "Project Workplan Activity"),
    "enable_extended_employee_lifecycle": ("Appointment Letter", "Work Commencement Notice", "Employment Contract"),
}

def _has_company_rows(doctype: str, company: str) -> bool:
    if not frappe.db.exists("DocType", doctype):
        return False
    meta = frappe.get_meta(doctype)
    if not meta.has_field("company"):
        # Never use an unscoped record as evidence for every company on the site.
        return False
    return bool(frappe.db.exists(doctype, {"company": company}))

def migrate_company_feature_gates():
    if not frappe.db.exists("DocType", "Company Feature Settings"):
        return
    for name in frappe.get_all("Company Feature Settings", pluck="name"):
        doc = frappe.get_doc("Company Feature Settings", name)
        if parse_version(doc.configuration_version or "0") >= parse_version(TARGET_VERSION):
            continue
        for fieldname, doctypes in SIGNALS.items():
            if any(_has_company_rows(dt, doc.company) for dt in doctypes):
                doc.set(fieldname, 1)
        if doc.enable_procurement_controls == "Enabled":
            for fieldname in ("enforce_procurement_policy", "require_contract_linkage", "enforce_receipt_and_acceptance_controls", "enable_procurement_analysis"):
                doc.set(fieldname, 1)
        doc.configuration_version = TARGET_VERSION
        doc.save(ignore_permissions=True)
