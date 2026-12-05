from __future__ import annotations

import frappe

VALUE_MAP = {
    "custom_payroll_account_group": "payroll_account_group",
    "custom_require_allocation_before_project_closeout": "require_allocation_before_project_closeout",
    "custom_allow_post_closeout_adjustment": "allow_post_closeout_adjustment",
}

COMPANY_FIELDS = (
    "custom_shared_cost_settings_section",
    "custom_enable_shared_cost_allocation",
    "custom_shared_cost_default_cost_center",
    "custom_shared_cost_column",
    "custom_indirect_cost_expense_account",
    "custom_indirect_cost_recovery_account",
    "custom_payroll_account_group",
    "custom_shared_cost_closeout_section",
    "custom_require_allocation_before_project_closeout",
    "custom_allow_post_closeout_adjustment",
)


def execute():
    if frappe.db.exists("DocType", "Company Feature Settings"):
        company_meta = frappe.get_meta("Company")
        readable = [field for field in VALUE_MAP if company_meta.has_field(field)]
        for company in frappe.get_all("Company", pluck="name"):
            settings_name = frappe.db.get_value(
                "Company Feature Settings", {"company": company}, "name"
            )
            if not settings_name:
                continue
            old = frappe.db.get_value("Company", company, readable, as_dict=True) or {}
            doc = frappe.get_doc("Company Feature Settings", settings_name)
            changed = False
            for old_field, new_field in VALUE_MAP.items():
                value = old.get(old_field)
                if value in (None, "") or not doc.meta.has_field(new_field):
                    continue
                current = doc.get(new_field)
                default = doc.meta.get_field(new_field).default
                if current not in (None, "", default, int(default or 0)):
                    continue
                doc.set(new_field, value)
                changed = True
            if changed:
                doc.flags.ignore_permissions = True
                doc.save()

    for fieldname in COMPANY_FIELDS:
        name = frappe.db.get_value(
            "Custom Field", {"dt": "Company", "fieldname": fieldname}, "name"
        )
        if name:
            frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)

    frappe.clear_cache(doctype="Company")
