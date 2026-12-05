frappe.ui.form.on("Official Memorandum", {
    refresh(frm) {
        frm.set_query("project", () => ({ filters: frm.doc.company ? { company: frm.doc.company } : {} }));
        frm.set_query("reference_doctype", () => ({ filters: { istable: 0, issingle: 0 } }));
    },
    company(frm) {
        if (frm.doc.project) frm.set_value("project", null);
    },
    include_data_table(frm) {
        if (!frm.doc.include_data_table && (frm.doc.data_rows || []).length) {
            frappe.confirm(__("Clear all structured data rows?"), () => {
                frm.clear_table("data_rows");
                frm.refresh_field("data_rows");
            }, () => frm.set_value("include_data_table", 1));
        }
    },
});
