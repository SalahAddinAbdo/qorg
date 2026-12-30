frappe.ui.form.on("Asset Incident", {
  refresh(frm) {
    if (frm.is_new() || frm.doc.docstatus === 2) return;
    if (frm.doc.asset && frm.doc.decision === "Repair" && frappe.model.can_create("Asset Repair")) {
      frm.add_custom_button(frm.doc.asset_repair ? __("Open Asset Repair") : __("Create Asset Repair"), () => {
        frappe.call({
          method: "qorg.qorg.inventory_asset_custody.actions.make_asset_repair",
          args: { name: frm.doc.name },
          callback: (r) => {
            if (!r.message) return;
            frappe.model.sync(r.message);
            frappe.set_route("Form", "Asset Repair", r.message.name);
          }
        });
      }, __("Create"));
    }
    if (frm.doc.responsible_person) {
      frm.add_custom_button(__("Send Incident Email"), () => frappe.call({
        method: "qorg.qorg.inventory_asset_custody.actions.send_incident_email",
        args: { name: frm.doc.name },
        freeze: true,
        callback: () => frappe.show_alert(__("Email queued"))
      }), __("Communication"));
    }
  }
});
