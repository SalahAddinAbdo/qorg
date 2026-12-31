frappe.ui.form.on("Procurement Policy Rule", {
    setup(frm) {
        frm.set_query("procurement_method", () => ({
            filters: { docstatus: 1, disabled: 0 },
        }));
    },
});
