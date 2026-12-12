frappe.ui.form.on("Experience Profile", {
    async onload(frm) {
        if (frm.is_new() && !(frm.doc.modules || []).length && !(frm.doc.attention_providers || []).length) {
            await apply_professional_defaults(frm);
        }
    },

    refresh(frm) {
        frm.set_query("inherits_from", () => ({
            filters: frm.is_new() ? {} : { name: ["!=", frm.doc.name] },
        }));

        if (!frappe.user.has_role("System Manager")) return;

        frm.add_custom_button(__("Preview and Validate"), () => preview_profile(frm), __("Experience"));
        if (frm.doc.preset && frm.doc.preset !== "Custom") {
            frm.add_custom_button(__("Apply Preset Template"), () => apply_preset(frm, true), __("Experience"));
        }
    },

    preset(frm) {
        if (!frm.doc.preset || frm.doc.preset === "Custom") return;
        apply_preset(frm, false);
    },

    status(frm) {
        if (frm.doc.status === "Active") frm.set_value("enabled", 1);
        if (frm.doc.status === "Inactive") frm.set_value("enabled", 0);
    },

    enabled(frm) {
        if (frm.doc.enabled && frm.doc.status === "Inactive") frm.set_value("status", "Active");
    },
});


async function apply_professional_defaults(frm) {
    const response = await frappe.call({ method: "qorg.qorg.experience.api.get_default_profile_rows" });
    const defaults = response.message || {};
    if (defaults.preset && !frm.doc.preset) await frm.set_value("preset", defaults.preset);
    frm.clear_table("modules");
    for (const source of defaults.modules || []) {
        const row = frm.add_child("modules");
        for (const fieldname of ["enabled", "module_key", "label", "workspace", "feature_key", "sequence", "show_on_mobile"]) row[fieldname] = source[fieldname] ?? null;
    }
    frm.clear_table("attention_providers");
    for (const source of defaults.attention_providers || []) {
        const row = frm.add_child("attention_providers");
        for (const fieldname of ["enabled", "provider_key", "sequence", "item_limit"]) row[fieldname] = source[fieldname] ?? null;
    }
    frm.refresh_fields(["modules", "attention_providers"]);
}

async function apply_preset(frm, force_prompt) {
    const existing = (frm.doc.modules || []).length;
    if (existing || force_prompt) {
        const accepted = await new Promise((resolve) => {
            frappe.confirm(
                existing
                    ? __("Replace the current module rows with an independent copy of the selected preset?")
                    : __("Copy the selected preset into this profile?"),
                () => resolve(true),
                () => resolve(false)
            );
        });
        if (!accepted) return;
    }

    const response = await frappe.call({
        method: "qorg.qorg.experience.api.get_preset_template",
        args: { preset: frm.doc.preset },
        freeze: true,
        freeze_message: __("Preparing preset template..."),
    });
    const modules = response.message?.modules || [];
    frm.clear_table("modules");
    for (const source of modules) {
        const row = frm.add_child("modules");
        for (const fieldname of ["enabled", "module_key", "label", "workspace", "feature_key", "sequence", "show_on_mobile"]) {
            row[fieldname] = source[fieldname] ?? null;
        }
    }
    frm.refresh_field("modules");
    frm.dirty();
    frappe.show_alert({ message: __("Preset copied. The rows are now independent and editable."), indicator: "green" });
}

async function preview_profile(frm) {
    if (frm.is_new() || frm.is_dirty()) {
        frappe.msgprint({
            title: __("Save Required"),
            message: __("Save the profile before previewing it so the server validates the exact persisted configuration."),
            indicator: "orange",
        });
        return;
    }

    const response = await frappe.call({
        method: "qorg.qorg.experience.api.preview_profile",
        args: {
            profile_name: frm.doc.name,
            company: frm.doc.company || null,
            language: frm.doc.language || null,
            device_class: frm.doc.device_class === "Any" ? null : frm.doc.device_class,
        },
        freeze: true,
        freeze_message: __("Validating experience profile..."),
    });
    show_diagnostics(frm, response.message || {});
}

function show_diagnostics(frm, diagnostics) {
    const checks = diagnostics.checks || [];
    const preview = diagnostics.preview || {};
    const modules = preview.modules || [];
    const chain = diagnostics.profile_chain || [];
    const escape = frappe.utils.escape_html;
    const check_html = checks.map((row) => `
        <li class="qorg-profile-check qorg-profile-check--${row.ok ? "pass" : "fail"}">
            <span aria-hidden="true">${row.ok ? "✓" : "!"}</span>
            <span>${escape(__(row.message || ""))}</span>
        </li>`).join("");
    const module_html = modules.length
        ? modules.map((row) => `<li>${escape(__(row.label || row.workspace || row.key || ""))}</li>`).join("")
        : `<li>${escape(__("No permitted modules were resolved."))}</li>`;

    const dialog = new frappe.ui.Dialog({
        title: __("Experience Profile Preview"),
        size: "large",
        fields: [{ fieldtype: "HTML", fieldname: "preview_html" }],
        primary_action_label: __("Close"),
        primary_action() { dialog.hide(); },
    });
    dialog.fields_dict.preview_html.$wrapper.html(`
        <div class="qorg-profile-preview">
            <div class="qorg-profile-preview__summary">
                <div><strong>${escape(__("Profile"))}</strong><span>${escape(diagnostics.selected_profile || frm.doc.name)}</span></div>
                <div><strong>${escape(__("Inheritance Chain"))}</strong><span>${escape(chain.join(" → ") || __("None"))}</span></div>
                <div><strong>${escape(__("Modules"))}</strong><span>${modules.length}</span></div>
                <div><strong>${escape(__("Result"))}</strong><span>${escape(diagnostics.ok ? __("Valid") : __("Review Required"))}</span></div>
            </div>
            <h5>${escape(__("Validation Checks"))}</h5>
            <ul class="qorg-profile-checks">${check_html}</ul>
            <h5>${escape(__("Effective Modules"))}</h5>
            <ol class="qorg-profile-modules">${module_html}</ol>
        </div>`);
    dialog.show();
}


frappe.ui.form.on("Journey Profile Row", {
    form_render(frm, cdt, cdn) {
        const row = locals[cdt][cdn];
        const grid = frm.fields_dict.journey_profiles?.grid;
        const grid_row = grid?.grid_rows_by_docname?.[cdn];
        if (grid?.get_field("journey")) grid.get_field("journey").get_query = () => ({filters: {enabled: 1}});
        if (!row?.journey || !grid_row) return;
        frappe.model.with_doc("Document Journey", row.journey, () => {
            const journey = frappe.get_doc("Document Journey", row.journey);
            const keys = (journey.stages || []).filter((stage) => stage.enabled).map((stage) => stage.stage_key);
            ["hidden_stage_keys", "stage_order"].forEach((fieldname) => {
                const control = grid_row.get_field?.(fieldname);
                if (!control) return;
                control.df.description = __(fieldname === "hidden_stage_keys"
                    ? "Enter one stage key per line. Available keys: {0}"
                    : "Enter stage keys in the required display order, one per line. Available keys: {0}", [keys.join(", ")]);
                control.refresh?.();
            });
        });
    },
    journey(frm, cdt, cdn) {
        frappe.model.set_value(cdt, cdn, "hidden_stage_keys", "");
        frappe.model.set_value(cdt, cdn, "stage_order", "");
    },
});
