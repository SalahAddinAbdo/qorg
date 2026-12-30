// Project budgets are managed through Budget Line; leave native ERPNext Budget available separately.
frappe.ui.form.on("Project", {
    refresh(frm) {
        if (frm.is_new() || !frappe.model.can_create("Budget Line")) return;
        frm.add_custom_button(__("Budget Line"), () => {
            frappe.new_doc("Budget Line", { project: frm.doc.name });
        }, __("Create"));
    },
});
