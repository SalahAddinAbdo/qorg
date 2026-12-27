frappe.ui.form.on("Travel Request", {
    setup(frm) {
        frm.set_query("qorg_task", () => ({ filters: frm.doc.qorg_project ? { project: frm.doc.qorg_project } : { name: "__none" } }));
        frm.set_query("qorg_budget_line", () => ({ filters: frm.doc.qorg_project ? { project: frm.doc.qorg_project, is_group: 0 } : { name: "__none" } }));
        frm.set_query("qorg_funding_agreement", () => ({ filters: frm.doc.qorg_project ? { project: frm.doc.qorg_project } : { name: "__none" } }));
        frm.set_query("qorg_cost_center",()=>({filters:{company:frm.doc.company}}));
    },
    qorg_project(frm) {
        frm.set_value("qorg_task", null);
        frm.set_value("qorg_budget_line", null);
        frm.set_value("qorg_funding_agreement", null);
    },
    refresh(frm) {
        const active = frappe.workflow.get_workflow_name(frm.doctype);
        const closed = !!frm.doc.qorg_closed_on || (frm.doc.workflow_state === "Closed" && !frm.doc.qorg_reopened_on);
        const open = frm.doc.docstatus === 1 && !closed;
        if (open && !frm.doc.qorg_returned && !frm.doc.qorg_departed) {
            frm.add_custom_button(__("Mark Departed"), () => call(frm, "mark_departed"), __("Actions"));
            if (frm.doc.qorg_vehicle_required && !frm.doc.qorg_vehicle_request) frm.add_custom_button(__("Vehicle Request"), () => call(frm, "make_vehicle_request", true, "Vehicle Request"), __("Create"));
        }
        if (open && frm.doc.qorg_departed && !frm.doc.qorg_returned) {
            frm.add_custom_button(__("Mark Returned"), () => call(frm, "mark_returned"), __("Actions"));
        }
        if (open && frm.doc.qorg_returned) {
            frm.add_custom_button(__("Travel Report"), () => call(frm, "make_report", true), __("Create"));
            frm.add_custom_button(__("Expense Claim"), () => choose_currency(frm, "get_claim_options", "make_claim", "Expense Claim"), __("Create"));
        }
        if (frm.doc.docstatus === 1) {
            if(open&&!frm.doc.qorg_returned) frm.add_custom_button(__("Employee Advance"), () => choose_currency(frm, "get_advance_options", "make_advance", "Employee Advance"), __("Create"));
            frm.add_custom_button(__("Refresh Settlement"), () => call(frm, "refresh_settlement"), __("Actions"));
            frm.add_custom_button(__("Check Closure"), () => call(frm, "closure_check"), __("Actions"));
            if (!active && open && frm.doc.qorg_returned && frappe.user.has_role("HR Manager")) frm.add_custom_button(__("Close Travel"), () => call(frm, "close_travel"), __("Actions"));
            if (!active && closed && frappe.user.has_role("HR Manager")) frm.add_custom_button(__("Reopen Travel"), () => reopen_travel(frm), __("Actions"));
        }
    }
});
frappe.ui.form.on("Travel Request Costing", {
    qorg_method: preview_cost,
    qorg_quantity: preview_cost,
    qorg_days: preview_cost,
    qorg_nights: preview_cost,
    qorg_persons: preview_cost,
    qorg_distance: preview_cost,
    qorg_percentage: preview_cost,
    qorg_reference_amount: preview_cost,
    qorg_unit_rate: preview_cost,
    qorg_requested_amount: preview_cost,
    qorg_approved_amount: preview_cost,
    qorg_exchange_rate: preview_cost,
    qorg_project(frm, cdt, cdn) { frappe.model.set_value(cdt, cdn, "qorg_budget_line", null); }
});
function preview_cost(frm, cdt, cdn) {
    const row = locals[cdt][cdn];
    const method = row.qorg_method || "Manual Amount";
    let amount = 0;
    if (method === "Fixed Amount") amount = flt(row.qorg_unit_rate);
    else if (method === "Unit Rate") amount = flt(row.qorg_quantity) * flt(row.qorg_unit_rate);
    else if (method === "Daily Rate") amount = flt(row.qorg_days) * flt(row.qorg_unit_rate);
    else if (method === "Nightly Rate") amount = flt(row.qorg_nights) * flt(row.qorg_unit_rate);
    else if (method === "Person Daily Rate") amount = flt(row.qorg_persons) * flt(row.qorg_days) * flt(row.qorg_unit_rate);
    else if (method === "Distance Rate") amount = flt(row.qorg_distance) * flt(row.qorg_unit_rate);
    else if (method === "Percentage") amount = flt(row.qorg_reference_amount) * flt(row.qorg_percentage) / 100;
    else if (method === "Manual Amount") amount = flt(row.qorg_requested_amount);
    frappe.model.set_value(cdt, cdn, "qorg_calculated_amount", flt(amount, precision("qorg_calculated_amount", row)));
    const rate = flt(row.qorg_exchange_rate || 1);
    frappe.model.set_value(cdt, cdn, "qorg_base_calculated", amount * rate);
    frappe.model.set_value(cdt, cdn, "qorg_base_requested", flt(row.qorg_requested_amount) * rate);
    frappe.model.set_value(cdt, cdn, "qorg_base_approved", flt(row.qorg_approved_amount) * rate);
}
function call(frm, method, route = false, target_doctype = null) {
    frappe.call({ method: `qorg.qorg.employee_mobility.travel_api.${method}`, args: { name: frm.doc.name }, freeze: true,
        callback(r) { if (route && r.message) frappe.set_route("Form", target_doctype || (method === "make_claim" ? "Expense Claim" : method === "make_report" ? "Travel Report" : "Employee Advance"), r.message); else frm.reload_doc(); } });
}

function choose_currency(frm, options_method, create_method, doctype) {
    frappe.call({ method: `qorg.qorg.employee_mobility.travel_api.${options_method}`, args: { name: frm.doc.name }, callback(r) {
        const options = r.message || [];
        if (!options.length) { frappe.msgprint(__("No eligible currency amount remains.")); return; }
        const dialog = new frappe.ui.Dialog({ title: __("Select Currency"), fields: [{ fieldname: "currency", label: __("Currency"), fieldtype: "Select", options: options.map(x => x.currency).join("\n"), reqd: 1 }], primary_action_label: __("Create"), primary_action(values) {
            frappe.call({ method: `qorg.qorg.employee_mobility.travel_api.${create_method}`, args: { name: frm.doc.name, currency: values.currency }, freeze: true, callback(res) { dialog.hide(); if (res.message) frappe.set_route("Form", doctype, res.message); } });
        }}); dialog.show();
    }});
}

function reopen_travel(frm) {
    frappe.prompt([{ fieldname: "reason", label: __("Reopen Reason"), fieldtype: "Small Text", reqd: 1 }], values => {
        frappe.call({ method: "qorg.qorg.employee_mobility.travel_api.reopen_travel", args: { name: frm.doc.name, reason: values.reason }, freeze: true, callback: () => frm.reload_doc() });
    }, __("Reopen Travel"), __("Reopen"));
}
