frappe.ui.form.on("Company Feature Settings", {
    setup(frm) {
        const company_filter = () => ({ filters: { company: frm.doc.company } });
        const account_filter = () => ({ filters: { company: frm.doc.company, is_group: 0 } });
        ["default_budget_period", "default_budget_period_rule",
         "default_payroll_cost_policy", "default_cost_distribution_profile", "default_shared_cost_rule",
         "default_procurement_policy"].forEach((fieldname) => frm.set_query(fieldname, company_filter));
        ["payroll_allocation_clearing_account", "payroll_allocation_rounding_account",
         "indirect_cost_expense_account", "indirect_cost_recovery_account", "payroll_account_group"].forEach(
            (fieldname) => frm.set_query(fieldname, account_filter)
        );
        frm.set_query("shared_cost_default_cost_center", () => ({ filters: { company: frm.doc.company, is_group: 0 } }));
    },
    company(frm) {
        ["default_budget_period", "default_budget_period_rule",
         "default_payroll_cost_policy", "default_cost_distribution_profile", "default_shared_cost_rule",
         "default_procurement_policy", "payroll_allocation_clearing_account",
         "payroll_allocation_rounding_account", "shared_cost_default_cost_center",
         "indirect_cost_expense_account", "indirect_cost_recovery_account", "payroll_account_group"].forEach(
            (fieldname) => frm.set_value(fieldname, null)
        );
    }
});
