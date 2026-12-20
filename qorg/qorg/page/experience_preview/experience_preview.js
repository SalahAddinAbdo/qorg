frappe.pages["experience-preview"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Experience Preview"), single_column: true});
    const root = $("<div class='experience-profile-preview-page'></div>").appendTo(page.main);
    const escape = value => frappe.utils.escape_html(String(value == null ? "" : value));
    let pendingPresentation = null;
    let generation = 0;
    page.add_field({label: __("Company"), fieldtype: "Link", fieldname: "company", options: "Company", change: load});
    page.add_field({label: __("Device"), fieldtype: "Select", fieldname: "device_class", options: ["Desktop", "Tablet", "Mobile"], default: "Desktop", change: load});
    page.set_primary_action(__("Refresh"), load, "refresh");
    const section = (title, body) => `<section data-page-section="${escape(({"Effective modules":"Effective Modules","Workspace availability":"Workspace Availability","Page configuration":"Page Configuration","Widget definitions":"Widget Definitions","Attention providers":"Attention Providers","Safe fallback":"Safe Fallback"})[title] || title)}"><h3>${escape(__(title))}</h3>${body}</section>`;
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
        const stats = [
            [__('Modules'), modules.length, 'grid'],
            [__('Available workspaces'), workspaces.filter(w => w.exists && w.permitted).length, 'layers'],
            [__('Enabled pages'), pages.filter(p => p.enabled).length, 'layout'],
            [__('Checks needing review'), checks.filter(c => !c.ok).length, 'alert-circle']
        ];
        root.html(`<header data-page-section="Header"><h2>${escape(effective.profile || __("Standard experience"))}</h2><p>${escape(data.valid ? __("Valid") : __("Review required"))} · ${escape(data.safe_fallback?.mode || "")}</p><small>${escape(__("Read-only effective configuration for the signed-in user"))}</small></header>
        <section class="ep-preview-controls" aria-label="${escape(__("Layout preview"))}">
          <label>${escape(__("Preview layout"))} <select class="ep-layout-select"><option value="default">${escape(__("Configured"))}</option><option value="compact">${escape(__("Compact"))}</option><option value="comfortable">${escape(__("Comfortable"))}</option></select></label>
          <span>${escape(__("Local preview only. No settings are saved."))}</span>
        </section>
        <section class="ep-component-sample" aria-label="${escape(__("Page appearance sample"))}">
          <div class="ep-sample-header"><strong>${escape(__("Header preview"))}</strong><small>${escape(__("Theme colors and spacing"))}</small></div>
          <div class="ep-sample-actions"><button type="button" disabled>${escape(__("Quick action preview"))}</button></div>
          <div class="ep-sample-metric"><span>${escape(__("Metric card preview"))}</span><strong>${escape(__("Sample"))}</strong></div>
        </section>
        <section class="ep-preview-summary" data-page-section="KPI Cards" aria-label="${escape(__("Experience health"))}">${stats.map(([label, value, icon]) => `<article class="ep-preview-card"><span class="ep-preview-icon" aria-hidden="true">${escape(icon === 'grid' ? '▦' : icon === 'layers' ? '▤' : icon === 'layout' ? '▧' : '•')}</span><strong>${escape(value)}</strong><span>${escape(label)}</span></article>`).join('')}</section>
        ${settings.preview_show_profiles === false ? "" : section("Effective modules", list(modules.map(m => row(m.label || m.workspace || m.key, "", ""))))}
        ${settings.preview_show_navigation === false ? "" : section("Workspace availability", list(workspaces.map(w => row(w.workspace || w.module_key || "Workspace", w.exists && w.permitted ? "Available" : "Unavailable", ""))))}
        ${section("Page configuration", list(pages.map(p => row(p.label, p.enabled ? "Enabled" : "Disabled", `${p.widget_count} ${__("widgets")}`))))}
        ${settings.preview_show_widgets === false ? "" : section("Widget definitions", list(pages.flatMap(p => p.widgets.map(w => row(w.label || w.key, p.label, `${w.type} · ${w.source}`)))))}
        ${section("Attention providers", list(providers.map(p => row(p.key, p.registered ? "Registered" : "Missing", p.enabled ? "Enabled" : "Disabled"))))}
        ${section("Validation", list(checks.map(c => row(c.message || "Check", c.ok ? "OK" : "Review", ""))))}
        ${section("Safe fallback", `<p>${escape(data.safe_fallback?.reason || __("Native Frappe surfaces remain available."))}</p>`)}`);
        root.find('.ep-layout-select').on('change', function () {
            root.toggleClass('ep-preview-compact', this.value === 'compact');
            root.toggleClass('ep-preview-comfortable', this.value === 'comfortable');
        });
        window.experiencePageComponents?.mount(root, 'experience-preview', {company: page.fields_dict.company?.get_value() || null, prefetched: pendingPresentation});
        pendingPresentation = null;
    }
    async function load() {
        const request = ++generation;
        window.experiencePageComponents?.invalidate(root);
        root.html(`<div class="experience-component-state" role="status">${escape(__("Loading experience preview"))}</div>`);
        try {
            const company = page.fields_dict.company?.get_value() || null;
            pendingPresentation = frappe.call({method: 'qorg.qorg.experience.page_presentation.get_page_presentation', args: {page: 'experience-preview', company}});
            pendingPresentation.catch(() => {});
            const response = await frappe.call({method: "qorg.qorg.experience.profile_governance.preview_effective_experience", args: {company: page.fields_dict.company?.get_value(), device_class: page.fields_dict.device_class?.get_value()}});
            if (request === generation) render(response.message || {});
        } catch (error) {
            if (request === generation) root.html(`<div class="experience-component-state" role="alert">${escape(__("Experience preview is unavailable"))}</div>`);
        }
    }
    load();
};
