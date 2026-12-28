frappe.ui.form.on("Design Preset",{refresh(frm){if(!frm.is_new())frm.add_custom_button(__("Open Design System Settings"),()=>frappe.set_route("Form","Design System Settings"));}});
