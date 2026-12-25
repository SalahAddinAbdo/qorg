frappe.ui.form.on("Print Settings", {
    async refresh(frm) {
        try {
            const result = await frappe.call({method: "qorg.printing.font_options.get_print_font_options"});
            const fonts = result.message || {};
            for (const [field, lang] of [["qorg_print_font_ar", "ar"], ["qorg_print_font_en", "en"]]) {
                const options = [{label: __("Frappe Default"), value: ""}, ...(fonts[lang] || []).map(name => ({label: name, value: name}))];
                frm.set_df_property(field, "options", options);
                frm.fields_dict.qorg_rules?.grid?.update_docfield_property(field, "options", options);
            }
            // Blank remains the stored inheritance value; the label is presentation only.
            frm.set_df_property("qorg_print_font_ar", "description", __("Frappe Default: use the system font when no general font is selected."));
            frm.set_df_property("qorg_print_font_en", "description", __("Frappe Default: use the system font when no general font is selected."));
            frm.fields_dict.qorg_rules?.grid?.refresh();
        } catch (error) {
            console.warn("QOrg print font choices unavailable", error);
        }
    },
    setup(frm) {
        // qorg_rules is a Table field on the standard Print Settings Single.
        // Configure its child Link query through the supported child-table API.
        frm.set_query("target_print_format", "qorg_rules", (doc, cdt, cdn) => { const row=locals[cdt][cdn]; return {filters:{doc_type:row.document_type || "",disabled:0}}; });
        frm.set_query("document_type", "qorg_rules", () => ({
            filters: {
                istable: 0,
                issingle: 0,
                is_virtual: 0,
            },
        }));
    },

    qorg_apply_formats(frm) {
        frappe.call({
            method: "qorg.qorg.project_management.print_settings_integration.apply_print_formats",
            freeze: true,
            freeze_message: __("Applying managed print formats..."),
            callback() {
                frm.reload_doc();
            },
        });
    },
});
