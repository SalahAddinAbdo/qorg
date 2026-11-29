frappe.ui.form.on("Employee", {
    setup(frm) {
        frm.set_query("shift_location", "qorg_allowed_attendance_locations", () => ({
            filters: { checkin_radius: [">", 0] },
        }));
    },
    async refresh(frm) {
        const enabled = Boolean(
            await frappe.db.get_single_value("HR Settings", "qorg_enable_web_attendance"),
        );
        frm.toggle_display("qorg_attendance_locations_section", enabled);
        frm.toggle_display("qorg_allowed_attendance_locations", enabled);
    },
});
