frappe.pages["executive-brief"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Executive Brief"), single_column: true});
    const root = $('<div class="experience-executive-brief"></div>').appendTo(page.main);
    const escape = value => frappe.utils.escape_html(String(value == null ? "" : value));
    let generation = 0;
    let payload = null;
    let selectedCompany = null;
    function button(label, value, index, kind) {
        return `<button type="button" data-kind="${kind}" data-index="${index}"><span>${escape(__(label))}</span>${value}</button>`;
    }
    function render(data) {
        payload = data;
        scheduleRefresh(data.settings || {});
        if (data.disabled) {root.html(`<p class="experience-component-state">${escape(__("Executive Brief is disabled in Experience Settings."))}</p>`);return;}
        const settings = data.settings || {};
        const chartRows = (data.analytics || []).filter(x => Number.isFinite(Number(x.value)) && Number(x.value) >= 0);
        const maxChartValue = Math.max(1, ...chartRows.map(x => Number(x.value)));
        const bindings = data.widgets || [];
        const allowed = data.allowed_widget_keys || [];
        const showMetrics = allowed.includes("executive_metrics") && settings.executive_show_metrics !== false;
        const showAttention = allowed.includes("attention_center") && settings.executive_show_attention !== false;
        const configuredMetrics = bindings.find(w => w.key === "executive_metrics");
        const configuredAttention = bindings.find(w => w.key === "attention_center");
        const metrics = !showMetrics ? [] : (configuredMetrics ? configuredMetrics.items : (data.metrics || []));
        const attention = !showAttention ? [] : (configuredAttention ? configuredAttention.items : (data.attention?.items || []));
        const cards = metrics.map((m, i) => button(m.label, `<strong>${escape(m.display_value)}</strong><small>${escape(__(m.definition))}</small><em>${escape(m.scope)}</em>`, i, "metric")).join("");
        const alerts = attention.map((a, i) => button(a.label, `<small>${escape(a.description || "")}</small>`, i, "attention")).join("");
        root.html(`<header data-page-section="Header"><div><span>${escape(__("Organization snapshot"))}</span><h2>${escape(__("Executive Brief"))}</h2><p>${escape(data.company || __("Permitted records"))} · ${escape(data.profile || __("Standard experience"))}</p></div><small>${escape(__("As of"))}: ${escape(data.generated_at ? frappe.datetime.str_to_user(data.generated_at) : "")}</small></header>
        ${!showMetrics ? "" : `<section class="experience-executive-metrics" data-page-section="KPI Cards" aria-label="${escape(__("Key indicators"))}">${cards || `<p>${escape(__("No indicators are available for the current permissions."))}</p>`}</section>`}
        ${!showAttention ? "" : `<section class="experience-executive-attention" data-page-section="Needs Attention"><h3>${escape(__("Needs attention"))}</h3>${alerts || `<p>${escape(__("No attention items are currently visible."))}</p>`}</section>`}
        ${settings.executive_show_analytics === true ? `<section class="experience-executive-attention experience-analytics-panel" data-page-section="analytics"><h3>${escape(__("Current indicator distribution"))}</h3>${chartRows.length ? `<div class="experience-analytics-bars" role="list">${chartRows.map(a => `<div class="experience-analytics-bar" role="listitem"><span>${escape(__(a.label))}</span><div class="experience-analytics-track"><div class="experience-analytics-fill" style="width:${Math.min(100, 100 * Number(a.value) / maxChartValue).toFixed(2)}%"></div></div><strong>${escape(a.display_value || a.value)}</strong></div>`).join("")}</div>` : `<p>${escape(__("No current indicator data available."))}</p>`}</section>` : ""}
        <footer>${escape(__(data.explainability?.comparison_status || ""))} ${escape(__(data.explainability?.trend_status || ""))}</footer>`);
        const cols = Math.max(1, Math.min(4, Number(settings.page_card_columns) || 4));
        root.find('.experience-executive-metrics').css('grid-template-columns', `repeat(${cols}, minmax(0, 1fr))`);
        root.toggleClass('experience-compact', settings.page_density === 'Compact');
        window.experiencePageComponents?.mount(root, 'executive-brief', {company: selectedCompany});
        root.find('[data-kind]').on('click', function () {
            const index = Number(this.dataset.index);
            const item = this.dataset.kind === 'metric' ? metrics[index] : attention[index];
            if (!item || !Array.isArray(item.route) || !['List','Form','query-report'].includes(item.route[0])) return;
            if (item.route[0] === 'List') frappe.route_options = item.filters || {};
            frappe.set_route(...item.route);
        });
    }
    async function load() {
        const request = ++generation;
        root.html(`<div class="experience-component-state" role="status">${escape(__("Loading executive brief"))}</div>`);
        try {
            const response = await frappe.call({method: "qorg.qorg.experience.executive_brief.get_executive_brief", args: selectedCompany ? {company: selectedCompany} : {}});
            if (request === generation) render(response.message || {});
        } catch (error) {
            if (request === generation) root.html(`<div class="experience-component-state" role="alert">${escape(__("Executive brief is unavailable"))}</div>`);
        }
    }
    let refreshTimer = null;
    function scheduleRefresh(settings) {
        if (refreshTimer) clearTimeout(refreshTimer);
        const seconds = Math.max(60, Math.min(3600, Number(settings?.page_refresh_seconds) || 300));
        refreshTimer = setTimeout(() => {
            if (document.visibilityState === "visible" && $(wrapper).is(":visible")) load();
            else scheduleRefresh(settings);
        }, seconds * 1000);
    }
    page.set_primary_action(__("Refresh"), load, "refresh");
    load();
};
