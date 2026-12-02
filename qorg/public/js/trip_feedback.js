frappe.ui.form.on("Trip Feedback", {
    feedback_template(frm) {
        if (!frm.doc.feedback_template) {
            frm.clear_table("items");
            frm.refresh_field("items");
            return;
        }
        frappe.call({
            method: "qorg.qorg.employee_mobility.fleet_api.get_feedback_template",
            args: { template: frm.doc.feedback_template },
            callback(r) {
                frm.clear_table("items");
                (r.message || []).forEach((source) => {
                    const row = frm.add_child("items");
                    row.category = source.category;
                    row.criterion = source.criterion;
                    row.weight = source.weight;
                });
                frm.refresh_field("items");
                frm.dirty();
            },
        });
    },
});
