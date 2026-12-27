frappe.ui.form.on("Physical Verification", {
    setup(frm) {
        frm.set_query("warehouse", () => ({filters: {company: frm.doc.company, is_group: 0}}));
    },
    refresh(frm) {
        if (!frm.is_new() && frm.doc.docstatus === 0 && !frm.doc.snapshot_locked) {
            frm.add_custom_button(__("Load Snapshot"), () => frappe.confirm(
                __("Capture the current permitted inventory position? Book quantities and scope will be locked."),
                () => frappe.call({method:"qorg.qorg.inventory_asset_custody.verification_service.load_snapshot",
                    args:{name:frm.doc.name}, freeze:true, callback:()=>frm.reload_doc()})), __("Actions"));
        }
        if (frm.doc.docstatus === 1 && frm.doc.snapshot_digest && frappe.model.can_create("Stock Reconciliation")
                && (frm.doc.items || []).some(r => r.record_type === "Stock Item" && flt(r.variance_qty))) {
            frm.add_custom_button(__("Open or Create Draft Reconciliation"), ()=>frappe.call({
                method:"qorg.qorg.inventory_asset_custody.verification_service.create_adjustments",
                args:{name:frm.doc.name}, freeze:true, callback:r=>{
                    const result = (r.message || [])[0];
                    if (result) frappe.set_route("Form", result.doctype, result.name);
                    else frappe.msgprint(__("No stock quantity adjustments are required."));
                }
            }), __("Create"));
        }
        if (frm.doc.docstatus === 1 && frappe.model.can_read("Stock Reconciliation")) {
            const source = frm.doc.name;
            frappe.call({method:"qorg.qorg.inventory_asset_custody.verification_service.get_linked_reconciliation",
                args:{name:source}}).then(r=>{
                    if (frm.doc.name !== source || frm.doc.docstatus !== 1 || !r.message) return;
                    frm.add_custom_button(__("Open Linked Reconciliation"), ()=>
                        frappe.set_route("Form", "Stock Reconciliation", r.message.name), __("Accounting"));
                    frm.dashboard.add_indicator(r.message.docstatus === 1 ? __("Stock Reconciliation Submitted") : __("Stock Reconciliation Draft"), r.message.docstatus === 1 ? "green" : "orange");
                });
        }
        ["company", "verification_type", "scope", "warehouse", "asset_location", "project", "funding_source"].forEach(
            field => frm.set_df_property(field, "read_only", !!frm.doc.snapshot_locked));
    }
});
