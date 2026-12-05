frappe.ui.form.on("Employee Signature Configuration", {
    setup(frm) { frm.set_query("print_format", () => ({ filters: frm.doc.document_type ? { doc_type: frm.doc.document_type } : {} })); },
    document_type(frm) { frm.set_value("print_format", null); }
});
