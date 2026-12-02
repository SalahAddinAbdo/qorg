frappe.ui.form.on("Travel Report", {
    setup(frm) { frm.set_query("travel_request", () => ({ filters: { docstatus: 1, qorg_returned: 1 } })); },
    refresh(frm) {
        if (frm.doc.docstatus === 1) {
            frm.add_custom_button(__("Expense Claim"), () => frappe.call({ method: "qorg.qorg.employee_mobility.travel_api.make_claim",
                args: { name: frm.doc.travel_request, report: frm.doc.name }, freeze: true,
                callback: r => r.message && frappe.set_route("Form", "Expense Claim", r.message) }), __("Create"));
            frm.add_custom_button(__("Follow-up Tasks"), () => frappe.call({ method: "qorg.qorg.employee_mobility.report_api.make_tasks",
                args: { name: frm.doc.name }, freeze: true, callback: () => frm.reload_doc() }), __("Create"));
        }
    }
});
