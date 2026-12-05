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
    refresh(frm) {
        frm.dashboard.clear_headline();
        const enabled = [
            ["enable_inventory_acceptance_controls", __("Inventory Acceptance")],
            ["enable_asset_custody_controls", __("Asset Custody")],
            ["enable_transaction_cost_distribution", __("Transaction Cost Distribution")],
            ["enable_project_results_framework", __("Project Results Framework")],
            ["enable_extended_employee_lifecycle", __("Extended Employee Lifecycle")],
        ].filter(([fieldname]) => cint(frm.doc[fieldname])).map(([, label]) => label);
        const procurement = frm.doc.enable_procurement_controls;
        if (procurement && procurement !== "Disabled") enabled.push(__("Procurement Controls ({0})", [procurement]));
        const message = enabled.length
            ? __("Enabled optional extensions: {0}", [enabled.join(", ")])
            : __("No optional ERPNext/HRMS extension is enabled for this company. Standard cycles remain active.");
        frm.dashboard.set_headline(message, enabled.length ? "blue" : "green");
        frm.trigger("toggle_procurement_children");
    },
    enable_procurement_controls(frm) {
        frm.trigger("toggle_procurement_children");
    },
    toggle_procurement_children(frm) {
        const disabled = frm.doc.enable_procurement_controls === "Disabled";
        ["enforce_procurement_policy", "require_contract_linkage",
         "enforce_receipt_and_acceptance_controls", "enable_procurement_analysis"].forEach((fieldname) => {
            frm.set_df_property(fieldname, "read_only", disabled ? 1 : 0);
        });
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
