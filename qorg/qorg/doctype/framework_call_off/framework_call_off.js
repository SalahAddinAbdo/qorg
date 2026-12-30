frappe.ui.form.on("Framework Call Off", {
    refresh(frm) {
        if (frm.doc.docstatus !== 1 || frm.doc.status !== "Validated" || frm.doc.purchase_order) return;
        if (!frappe.model.can_create("Purchase Order")) return;
        frm.add_custom_button(__("Purchase Order"), () => {
            frappe.model.open_mapped_doc({
                method: "qorg.qorg.procurement_contracting.framework_order.make_purchase_order",
                frm
            });
        }, __("Create"));
    }
});
