frappe.pages["executive-brief"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Executive Brief"), single_column: true});
    page.set_primary_action(__("Refresh"), () => load(), "refresh");
    const root = $("<div class='experience-executive-brief'></div>").appendTo(page.main);
    const escape = (value) => frappe.utils.escape_html(String(value ?? ""));

    function render(payload) {
        const metrics = payload.metrics || [];
        const attention = payload.attention?.items || [];
        root.html(`
            <header><div><span>${escape(__("Organization snapshot"))}</span><h2>${escape(__("Executive Brief"))}</h2><p>${escape(payload.company || __("Permitted records"))} · ${escape(payload.profile || __("Standard experience"))}</p></div><small>${escape(__("As of"))}: ${escape(frappe.datetime.str_to_user(payload.generated_at))}</small></header>
            <section class="experience-executive-metrics" aria-label="${escape(__("Key indicators"))}">${metrics.map((metric) => `<button type="button" data-route='${escape(JSON.stringify(metric.route))}' data-filters='${escape(JSON.stringify(metric.filters || {}))}'><span>${escape(__(metric.label))}</span><strong>${escape(metric.display_value)}</strong><small>${escape(__(metric.definition))}</small><em>${escape(metric.scope)}</em></button>`).join("") || `<p>${escape(__("No indicators are available for the current permissions."))}</p>`}</section>
            <section class="experience-executive-attention"><h3>${escape(__("Needs attention"))}</h3>${attention.map((item) => `<button type="button" data-route='${escape(JSON.stringify(item.route || []))}'><span data-severity="${escape(item.severity)}">${escape(__(item.label))}</span><small>${escape(item.description || "")}</small></button>`).join("") || `<p>${escape(__("No attention items are currently visible."))}</p>`}</section>
            <footer>${escape(__(payload.explainability?.comparison_status || ""))} ${escape(__(payload.explainability?.trend_status || ""))}</footer>`);
        root.find("[data-route]").on("click", function () {
            const route = JSON.parse(this.dataset.route || "[]");
            const filters = JSON.parse(this.dataset.filters || "{}");
            frappe.route_options = filters;
            if (route.length) frappe.set_route(...route);
        });
    }
    async function load() {
        root.html(`<div class="experience-component-state">${escape(__("Loading executive brief"))}</div>`);
        try { const response = await frappe.call({method: "qorg.qorg.experience.executive_brief.get_executive_brief"}); render(response.message || {}); }
        catch (_error) { root.html(`<div class="experience-component-state">${escape(__("Executive brief is unavailable"))}</div>`); }
    }
    load();
};
