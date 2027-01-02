frappe.ui.form.on("Participation Application", {
    refresh(frm) {
        if (frm.is_new()) return;
        frm.add_custom_button(__("Initialize Assessments"), () => frappe.call({
            method: "qorg.qorg.volunteer_management.api.initialize_assessments",
            args: {application: frm.doc.name}, freeze: true,
            callback: r => frappe.msgprint(__("Assessments created: {0}", [(r.message || []).length]))
        }), __("Assessment"));
        if (frm.doc.final_decision !== "Selected") return;
        frm.add_custom_button(__("Create Engagement"), async () => {
            const create = values => frappe.call({
                method: "qorg.qorg.volunteer_management.api.create_engagement",
                args: {application: frm.doc.name, ...values}, freeze: true,
                callback: r => { if (r.message) frappe.set_route("Form", "Participation Engagement", r.message); }
            });
            const result = await frappe.db.get_value("External Opportunity", frm.doc.opportunity,
                ["expected_start_date", "expected_end_date", "qorg_supervisor", "responsible_employee", "company"]);
            const opportunity = result.message || {};
            const supervisor = opportunity.qorg_supervisor || opportunity.responsible_employee;
            if (opportunity.expected_start_date && supervisor) return create({});
            frappe.prompt([
                {fieldname: "start_date", label: __("Start Date"), fieldtype: "Date",
                    reqd: 1, default: opportunity.expected_start_date},
                {fieldname: "end_date", label: __("End Date"), fieldtype: "Date",
                    default: opportunity.expected_end_date},
                {fieldname: "supervisor", label: __("Supervisor"), fieldtype: "Link",
                    options: "Employee", reqd: 1, default: supervisor,
                    get_query: () => ({filters: {company: opportunity.company, status: "Active"}})}
            ], create, __("Create Engagement"), __("Create"));
        }, __("Create"));
    }
});
