frappe.ui.form.on("Travel Report", {
    setup(frm) { frm.set_query("travel_request", () => ({ filters: { docstatus: 1, qorg_returned: 1 } })); },
    refresh(frm) {
        if (frm.doc.docstatus === 1) {
            frm.add_custom_button(__("Expense Claim"), () => choose_claim_currency(frm), __("Create"));
            frm.add_custom_button(__("Follow-up Tasks"), () => frappe.call({ method: "qorg.qorg.employee_mobility.report_api.make_tasks",
                args: { name: frm.doc.name }, freeze: true, callback: () => frm.reload_doc() }), __("Create"));
        }
    }
});


function choose_claim_currency(frm) {
    const request = frm.doc.travel_request;
    const report = frm.doc.name;
    frappe.call({
        method: "qorg.qorg.employee_mobility.travel_api.get_claim_options",
        args: { name: request },
        callback(r) {
            if (frm.doc.name !== report || frm.doc.docstatus !== 1) return;
            const currencies = [...new Set((r.message || []).map(row => row.currency).filter(Boolean))];
            if (!currencies.length) {
                frappe.msgprint(__("No eligible currency amount remains."));
                return;
            }
            const create = currency => frappe.call({
                method: "qorg.qorg.employee_mobility.travel_api.make_claim",
                args: { name: request, report, currency }, freeze: true,
                callback: result => result.message && frappe.set_route("Form", "Expense Claim", result.message)
            });
            if (currencies.length === 1) {
                create(currencies[0]);
                return;
            }
            frappe.prompt([{ fieldname: "currency", label: __("Currency"), fieldtype: "Select",
                options: currencies.join("\n"), reqd: 1 }], values => create(values.currency),
                __("Select Currency"), __("Create"));
        }
    });
}
