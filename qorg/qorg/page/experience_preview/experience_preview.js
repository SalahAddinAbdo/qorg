frappe.pages["experience-preview"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Experience Preview"), single_column: true});
    const root = $("<div class='experience-profile-preview-page'></div>").appendTo(page.main);
    const escape = (value) => frappe.utils.escape_html(String(value ?? ""));
    page.add_field({label: __("Company"), fieldtype: "Link", fieldname: "company", options: "Company", change: load});
    page.add_field({label: __("Device"), fieldtype: "Select", fieldname: "device_class", options: ["Desktop", "Tablet", "Mobile"], default: "Desktop", change: load});
    page.set_primary_action(__("Refresh"), load, "refresh");
    async function load() {
        root.html(`<div class="experience-component-state">${escape(__("Loading experience preview"))}</div>`);
        try {
            const response = await frappe.call({method: "qorg.qorg.experience.profile_governance.preview_effective_experience", args: {company: page.fields_dict.company?.get_value(), device_class: page.fields_dict.device_class?.get_value()}});
            const data = response.message || {}; const effective = data.effective || {}; const modules = effective.modules || [];
            root.html(`<header><h2>${escape(effective.profile || __("Standard experience"))}</h2><p>${escape(data.valid ? __("Valid") : __("Review required"))} · ${escape(data.safe_fallback?.mode || "")}</p></header><section><h3>${escape(__("Effective modules"))}</h3><ol>${modules.map((item) => `<li>${escape(__(item.label || item.workspace || item.key))}</li>`).join("") || `<li>${escape(__("No modules resolved"))}</li>`}</ol></section><section><h3>${escape(__("Validation"))}</h3><ul>${(data.diagnostics?.checks || []).map((item) => `<li data-ok="${item.ok ? "1" : "0"}">${escape(__(item.message || ""))}</li>`).join("")}</ul></section>`);
        } catch (_error) { root.html(`<div class="experience-component-state">${escape(__("Experience preview is unavailable"))}</div>`); }
    }
    load();
};
