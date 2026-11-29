const TIME_ALLOCATION_HEADER_FIELDS = [
    "qorg_apply_time_allocation",
    "qorg_period_type",
    "qorg_period_start",
    "qorg_period_end",
    "qorg_attendance_hours",
    "qorg_variance_hours",
    "qorg_unallocated_hours",
    "qorg_allocation_complete",
    "qorg_employee_certified",
    "qorg_employee_certified_by",
    "qorg_employee_certified_on",
    "qorg_supervisor_certified",
    "qorg_supervisor_certified_by",
    "qorg_supervisor_certified_on",
];

const TIME_ALLOCATION_ROW_FIELDS = [
    "qorg_time_category",
    "qorg_cost_classification",
    "qorg_branch",
    "qorg_funding_source",
    "qorg_funding_agreement",
    "qorg_cost_center",
    "qorg_is_direct_cost",
    "qorg_attendance_source",
    "qorg_eligibility_status",
];

async function apply_time_allocation_visibility(frm) {
    // Re-read the Single on every form refresh so a setting changed by an
    // administrator takes effect without a stale per-form cache.
    frm.__time_allocation_enabled = Boolean(
        await frappe.db.get_single_value("HR Settings", "qorg_enable_time_allocation"),
    );
    const featureEnabled = frm.__time_allocation_enabled;
    frm.toggle_display("qorg_humanitarian_time_section", featureEnabled);
    TIME_ALLOCATION_HEADER_FIELDS.forEach((fieldname) => frm.toggle_display(fieldname, featureEnabled));
    TIME_ALLOCATION_ROW_FIELDS.forEach((fieldname) => {
        frm.fields_dict.time_logs?.grid.update_docfield_property(fieldname, "hidden", featureEnabled ? 0 : 1);
    });
    frm.refresh_field("time_logs");
}

frappe.ui.form.on("Timesheet", {
    setup(frm) {
        frm.set_query("qorg_funding_agreement", "time_logs", (doc, cdt, cdn) => {
            const row = locals[cdt][cdn];
            const filters = { status: ["in", ["Active", "Closing"]] };
            if (row.project) filters.project = row.project;
            if (row.qorg_funding_source) filters.donor = row.qorg_funding_source;
            return { filters };
        });
        frm.set_query("qorg_cost_center", "time_logs", () => ({
            filters: frm.doc.company ? { company: frm.doc.company, is_group: 0 } : { is_group: 0 },
        }));
        frm.set_query("qorg_branch", "time_logs", () => ({}));
    },
    async refresh(frm) {
        await apply_time_allocation_visibility(frm);
        if (!frm.is_new()) {
            frm.add_custom_button(
                __("Open Daily Timesheet Summary"),
                () => frappe.set_route("query-report", "Daily Timesheet Summary"),
                __("Reports"),
            );
        }
        ["qorg_employee_certified", "qorg_supervisor_certified"].forEach((fieldname) => {
            frm.set_df_property(fieldname, "read_only", frm.doc.docstatus !== 0);
        });
    },
    qorg_apply_time_allocation(frm) {
        if (!frm.doc.qorg_apply_time_allocation) {
            frm.set_value({
                qorg_employee_certified: 0,
                qorg_supervisor_certified: 0,
            });
        }
    },
    qorg_employee_certified(frm) {
        if (frm.doc.qorg_employee_certified && !frm.doc.qorg_allocation_complete) {
            frappe.msgprint(__("Allocate all time rows before employee certification."));
            frm.set_value("qorg_employee_certified", 0);
        }
    },
    qorg_supervisor_certified(frm) {
        if (frm.doc.qorg_supervisor_certified && !frm.doc.qorg_employee_certified) {
            frappe.msgprint(__("Employee certification is required before supervisor certification."));
            frm.set_value("qorg_supervisor_certified", 0);
        }
    },
});

frappe.ui.form.on("Timesheet Detail", {
    project(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        if (!row.project) return;
        frappe.db.get_value("Project", row.project, "custom_project_locked").then((result) => {
            if (result.message && result.message.custom_project_locked) {
                frappe.msgprint(__("The selected Project is locked."));
                frappe.model.set_value(cdt, cdn, "project", "");
            }
        });
    },
    qorg_time_category(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const mapping = {
            "Program Direct": "Direct",
            "Program Support": "Indirect",
            "Shared Support": "Shared",
            Administration: "Indirect",
            Fundraising: "Indirect",
            Training: "Indirect",
            Travel: "Indirect",
            Leave: "Non-working",
            Holiday: "Non-working",
            Unallocated: "Shared",
        };
        frappe.model.set_value(cdt, cdn, "qorg_cost_classification", mapping[row.qorg_time_category] || "Direct");
    },
});
