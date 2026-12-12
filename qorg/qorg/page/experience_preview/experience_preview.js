frappe.pages["experience-preview"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Experience Preview"), single_column: true});
    const root = $("<div class='experience-profile-preview-page'></div>").appendTo(page.main);
    const escape = value => frappe.utils.escape_html(String(value == null ? "" : value));
    let generation = 0;
    page.add_field({label: __("Company"), fieldtype: "Link", fieldname: "company", options: "Company", change: load});
    page.add_field({label: __("Device"), fieldtype: "Select", fieldname: "device_class", options: ["Desktop", "Tablet", "Mobile"], default: "Desktop", change: load});
    page.set_primary_action(__("Refresh"), load, "refresh");
    const section = (title, body) => `<section><h3>${escape(__(title))}</h3>${body}</section>`;
    const row = (label, status, detail) => `<li><strong>${escape(__(label))}</strong> <span>${escape(__(status))}</span>${detail ? `<small>${escape(detail)}</small>` : ""}</li>`;
    function render(data) {
        if (data.disabled) {root.html(section("Experience Preview", `<p>${escape(__("This page is disabled in Experience Settings."))}</p>`));return;}
        const settings = data.page_settings || {};
        const effective = data.effective || {};
        const pages = data.page_health || [];
        const modules = effective.modules || [];
        const workspaces = data.workspace_health || [];
        const providers = data.provider_health || [];
        const checks = data.diagnostics?.checks || [];
        const list = values => `<ul class="ep-list">${values.join("") || `<li>${escape(__("No entries"))}</li>`}</ul>`;
        root.html(`<header><h2>${escape(effective.profile || __("Standard experience"))}</h2><p>${escape(data.valid ? __("Valid") : __("Review required"))} · ${escape(data.safe_fallback?.mode || "")}</p><small>${escape(__("Read-only effective configuration for the signed-in user"))}</small></header>
        ${settings.preview_show_profiles === false ? "" : section("Effective modules", list(modules.map(m => row(m.label || m.workspace || m.key, "", ""))))}
        ${settings.preview_show_navigation === false ? "" : section("Workspace availability", list(workspaces.map(w => row(w.workspace || w.module_key || "Workspace", w.exists && w.permitted ? "Available" : "Unavailable", ""))))}
        ${section("Page configuration", list(pages.map(p => row(p.label, p.enabled ? "Enabled" : "Disabled", `${p.widget_count} ${__("widgets")}`))))}
        ${settings.preview_show_widgets === false ? "" : section("Widget definitions", list(pages.flatMap(p => p.widgets.map(w => row(w.label || w.key, p.label, `${w.type} · ${w.source}`)))))}
        ${settings.preview_show_widgets === false ? "" : section("Attention providers", list(providers.map(p => row(p.key, p.registered ? "Registered" : "Missing", p.enabled ? "Enabled" : "Disabled"))))}
        ${section("Validation", list(checks.map(c => row(c.message || "Check", c.ok ? "OK" : "Review", ""))))}
        ${section("Safe fallback", `<p>${escape(data.safe_fallback?.reason || __("Native Frappe surfaces remain available."))}</p>`)}`);
    }
    async function load() {
        const request = ++generation;
        root.html(`<div class="experience-component-state" role="status">${escape(__("Loading experience preview"))}</div>`);
        try {
            const response = await frappe.call({method: "qorg.qorg.experience.profile_governance.preview_effective_experience", args: {company: page.fields_dict.company?.get_value(), device_class: page.fields_dict.device_class?.get_value()}});
            if (request === generation) render(response.message || {});
        } catch (error) {
            if (request === generation) root.html(`<div class="experience-component-state" role="alert">${escape(__("Experience preview is unavailable"))}</div>`);
        }
    }
    load();
};
