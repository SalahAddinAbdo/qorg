frappe.ui.form.on("Employee Signature", {
    is_employee(frm) {
        if (frm.doc.is_employee === "No") {
            frm.set_value("employee_ref", null);
            frm.set_value("full_name", "");
            frm.set_value("user_id", null);
            frm.set_value("designation", null);
            frm.set_value("phone_number", null);
        } else if (frm.doc.is_employee === "Yes") {
            frm.set_value("full_name", "");
            frm.set_value("user_id", null);
        }
    },
    async employee_ref(frm) {
        const employee = frm.doc.employee_ref;
        if (frm.doc.is_employee !== "Yes" || !employee) return;
        const result = await frappe.db.get_value("Employee", employee,
            ["employee_name", "user_id", "designation", "cell_number"]);
        if (frm.doc.employee_ref !== employee || frm.doc.is_employee !== "Yes") return;
        const value = result.message || {};
        await frm.set_value({
            full_name: value.employee_name || "",
            user_id: value.user_id || "",
            designation: value.designation || "",
            phone_number: value.cell_number || ""
        });
    }
});
