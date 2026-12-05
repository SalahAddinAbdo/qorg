import frappe

FIELDS = ['budget_control_tab', 'default_control_settings_section', 'qorg_enable_period_budget_control', 'qorg_default_budget_period', 'budget_control_column', 'qorg_commitment_control_action', 'custom_payroll_allocation_section', 'custom_enable_payroll_allocation', 'custom_require_full_payroll_allocation', 'custom_payroll_allocation_column_2', 'custom_payroll_allocation_clearing_account', 'custom_payroll_allocation_rounding_account', 'custom_payroll_liability_section', 'custom_payroll_liability_allocation_policy', 'custom_enforce_liability_dimensions_on_payment', 'custom_payroll_liability_column_2', 'custom_employee_funding_disclosure_level', 'custom_allocation_rollback_section', 'custom_posted_allocation_rollback_policy', 'custom_original_cancellation_within_days', 'custom_require_allocation_cancellation_reason', 'custom_enable_shared_cost_allocation', 'custom_shared_cost_default_cost_center', 'custom_indirect_cost_expense_account', 'custom_indirect_cost_recovery_account']

def execute():
    for fieldname in FIELDS:
        name = frappe.db.get_value("Custom Field", {"dt":"Company", "fieldname":fieldname}, "name")
        if name:
            frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
    frappe.clear_cache(doctype="Company")
