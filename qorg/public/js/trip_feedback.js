frappe.ui.form.on("Trip Feedback", {
    setup(frm) {
        frm.set_query("vehicle_trip", () => ({query:"qorg.qorg.employee_mobility.feedback.eligible_trip_query"}));
    },
    refresh(frm) {
        const grid = frm.fields_dict.items.grid;
        // The server snapshots the questionnaire. Only ratings and comments are editable.
        grid.cannot_add_rows = true;
        grid.cannot_delete_rows = true;
        ["category", "criterion", "weight"].forEach(field => grid.update_docfield_property(field, "read_only", 1));
        if (!frm.is_new()) frm.set_df_property("vehicle_trip", "read_only", 1);
        const own = frm.doc.reviewer_user === frappe.session.user;
        if (!frm.is_new() && !own) {
            ["items", "general_comments", "safety_incident", "confidential"].forEach(field =>
                frm.set_df_property(field, "read_only", 1));
        }
        if (frm.doc.docstatus === 1 && frm.doc.follow_up_status === "Open" &&
            frappe.user.has_role(["Fleet Manager","HR Manager","System Manager"])) {
            frm.add_custom_button(__("Resolve Feedback Follow-up"), () => frappe.prompt(
                [{fieldname:"resolution",label:__("Resolution"),fieldtype:"Small Text",reqd:1}],
                values => frappe.call({method:"qorg.qorg.employee_mobility.fleet_api.resolve_feedback",type:"POST",
                    args:{name:frm.doc.name,resolution:values.resolution},freeze:true}).then(()=>frm.reload_doc())
            ), __("Actions"));
        }
        if (frm.is_new()) {
            frm.set_intro(__("Save the trip reference first to load your fixed questionnaire. Fleet can also request feedback for confirmed passengers."));
        }
    },
});
