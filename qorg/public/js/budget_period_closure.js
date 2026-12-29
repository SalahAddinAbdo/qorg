frappe.ui.form.on("Budget Period", {
    refresh(frm) {
        if (frm.is_new()) return;
        if (frm.doc.status === "Open") {
            frm.add_custom_button(__("Close Period"), () => frappe.confirm(
                __("Close this period and carry open commitments forward when a target is selected?"),
                () => frappe.call({
                    method: "qorg.qorg.finance_period_control.cross_period.close_budget_period",
                    args: {period: frm.doc.name, carry_forward_to: frm.doc.carry_forward_to},
                    freeze: true, callback: () => frm.reload_doc()
                })
            ), __("Actions"));
        }
        if (frm.doc.status === "Closed") {
            frm.add_custom_button(__("Reopen Period"), () => frappe.confirm(
                __("Reopen this period and reverse its carry-forward entries? Downstream consumption must be reversed first."),
                () => frappe.call({
                    method: "qorg.qorg.finance_period_control.cross_period.reopen_budget_period",
                    args: {period: frm.doc.name}, freeze: true, callback: () => frm.reload_doc()
                })
            ), __("Actions"));
        }
    }
});
