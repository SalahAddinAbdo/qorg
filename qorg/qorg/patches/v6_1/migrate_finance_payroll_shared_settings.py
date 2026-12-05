from __future__ import annotations

import frappe

FIELD_MAP = {
    "qorg_enable_period_budget_control": "enable_budget_control",
    "qorg_default_budget_period": "default_budget_period",
    "qorg_commitment_control_action": "commitment_control_action",
    "custom_enable_payroll_allocation": "enable_payroll_allocation",
    "custom_require_full_payroll_allocation": "require_full_payroll_allocation",
    "custom_payroll_allocation_clearing_account": "payroll_allocation_clearing_account",
    "custom_payroll_allocation_rounding_account": "payroll_allocation_rounding_account",
    "custom_enable_shared_cost_allocation": "enable_shared_cost_allocation",
    "custom_shared_cost_default_cost_center": "shared_cost_default_cost_center",
    "custom_indirect_cost_expense_account": "indirect_cost_expense_account",
    "custom_indirect_cost_recovery_account": "indirect_cost_recovery_account",
}

LEGACY_VALUE_MAP = {
    "qorg_commitment_control_action": {
        "Inherit Accounts Settings": "Use Global",
        "Use Accounts Settings": "Use Global",
        "Inherit": "Use Global",
        "Warning": "Warn",
        "Block": "Stop",
        "Prevent": "Stop",
        "Stop Transaction": "Stop",
    },
}


def normalize_legacy_value(old_field, new_field, value, df=None):
    value = LEGACY_VALUE_MAP.get(old_field, {}).get(value, value)
    if df and df.fieldtype == "Select" and value not in (None, ""):
        options = [x.strip() for x in (df.options or "").splitlines() if x.strip()]
        if options and value not in options:
            frappe.throw(
                "Cannot migrate legacy value {0} from {1} to {2}. "
                "Allowed values are: {3}".format(
                    repr(value), old_field, new_field, ", ".join(options)
                )
            )
    return value



def execute():
    if not frappe.db.exists("DocType", "Company Feature Settings"):
        return
    company_meta = frappe.get_meta("Company")
    available = [field for field in FIELD_MAP if company_meta.has_field(field)]
    if not available:
        return
    for company in frappe.get_all("Company", pluck="name"):
        legacy = frappe.db.get_value("Company", company, available, as_dict=True) or {}
        if not any(value not in (None, "") for value in legacy.values()):
            continue
        name = frappe.db.get_value("Company Feature Settings", {"company": company}, "name")
        doc = frappe.get_doc("Company Feature Settings", name) if name else frappe.new_doc("Company Feature Settings")
        if not name:
            doc.company = company
            doc.enabled = 1
        changed = False
        for old_field, new_field in FIELD_MAP.items():
            value = legacy.get(old_field)
            if value in (None, "") or not doc.meta.has_field(new_field):
                continue
            current = doc.get(new_field)
            df = doc.meta.get_field(new_field)
            value = normalize_legacy_value(
                old_field, new_field, value, df=df
            )
            default_value = df.default if df else None
            # Empty, inheritance, and untouched schema defaults are replaceable.
            # Explicit company values and previously migrated values are preserved.
            if current not in (None, "", "Use Global", default_value):
                continue
            doc.set(new_field, value)
            changed = True
        if changed:
            doc.flags.ignore_permissions = True
            doc.save()
