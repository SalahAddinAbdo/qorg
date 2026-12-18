frappe.pages["executive-brief"].on_page_load = function (wrapper) {
    const page = frappe.ui.make_app_page({parent: wrapper, title: __("Executive Brief"), single_column: true});
    const root = $('<div class="experience-executive-brief"></div>').appendTo(page.main);
    const escape = value => frappe.utils.escape_html(String(value == null ? "" : value));
    const paths = {
        dashboard: '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/><rect x="14" y="14" width="7" height="7" rx="1"/>',
        project: '<rect x="4" y="4" width="16" height="16" rx="2"/><path d="M8 9h8M8 13h8M8 17h5"/>',
        purchase: '<path d="M3 5h2l2 11h11l3-8H6M9 21h.01M18 21h.01"/>',
        invoice: '<path d="M6 3h12v18l-3-2-3 2-3-2-3 2zM9 8h6M9 12h6"/>',
        asset: '<rect x="4" y="7" width="16" height="14" rx="2"/><path d="M9 7V5a3 3 0 0 1 6 0v2M4 13h16"/>',
        travel: '<path d="M3 7h18v13H3zM9 7V5a2 2 0 0 1 2-2h2a2 2 0 0 1 2 2v2M3 13h18"/>',
        training: '<path d="m2 9 10-5 10 5-10 5zM6 12v6c4 3 8 3 12 0v-6M22 9v7"/>',
        arrow: '<path d="M5 12h14m-6-6 6 6-6 6"/>'
    };
    const icon = name => `<svg viewBox="0 0 24 24" width="24" height="24" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${paths[name] || paths.project}</svg>`;
    const metricIcons = {active_projects: 'project', open_purchase_orders: 'purchase', outstanding_receivables: 'invoice', asset_incidents: 'asset', travel_settlements: 'travel', training_followups: 'training'};
    let generation = 0;
    const selectedCompany = null;
    let refreshTimer = null;
    let latest = null;
    let disposed = false;
    let loading = false;
    let refreshQueued = false;
    const validRoute = item => Array.isArray(item?.route) && item.route.length >= 2 && item.route.length <= 4 && ["List", "Form", "query-report"].includes(item.route[0]);
    function navigate(item) {
        if (!validRoute(item)) return;
        if (item.route[0] === "List") frappe.route_options = item.filters || {};
        frappe.set_route(...item.route);
    }
    function render(data) {
        latest = data;
        const settings = data.settings || {};
        scheduleRefresh(settings);
        if (data.disabled) {
            root.html(`<p class="mw-empty" role="status">${escape(__("Executive Brief is disabled in Experience Settings."))}</p>`);
            return;
        }
        const bindings = Array.isArray(data.widgets) ? data.widgets : [];
        const allowed = Array.isArray(data.allowed_widget_keys) ? data.allowed_widget_keys : [];
        const showMetrics = allowed.includes("executive_metrics") && settings.executive_show_metrics !== false;
        const showAttention = allowed.includes("attention_center") && settings.executive_show_attention !== false;
        const configuredMetrics = bindings.find(w => w.key === "executive_metrics");
        const configuredAttention = bindings.find(w => w.key === "attention_center");
        const metrics = !showMetrics ? [] : (configuredMetrics && Array.isArray(configuredMetrics.items) ? configuredMetrics.items : (data.metrics || []));
        const attention = !showAttention ? [] : (configuredAttention && Array.isArray(configuredAttention.items) ? configuredAttention.items : (data.attention?.items || []));
        const quickActions = settings.executive_show_actions === false ? [] : (Array.isArray(data.metrics) ? data.metrics : []).filter(validRoute).slice(0, 4);
        const analytics = (data.analytics || []).filter(x => Number.isFinite(Number(x.value)) && Number(x.value) >= 0);
        const maximum = Math.max(1, ...analytics.map(x => Number(x.value)));
        const metricMarkup = metrics.map((m, i) => `<button type="button" class="mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action eb-card" data-kind="metric" data-index="${i}" ${validRoute(m) ? "" : "disabled"}><span class="mw-metric-icon qorg-home-metric__icon" aria-hidden="true">${icon(metricIcons[m.key] || "project")}</span><span class="mw-metric-label">${escape(__(m.label || "Indicator"))}</span><strong>${escape(m.display_value ?? m.value ?? "")}</strong><span class="mw-metric-context">${escape(__(m.definition || ""))}${m.scope ? " · " + escape(m.scope) : ""}</span><span class="mw-metric-arrow" aria-hidden="true">${icon("arrow")}</span></button>`).join("");
        const attentionMarkup = attention.map((a, i) => `<button type="button" class="mw-item eb-item" data-kind="attention" data-index="${i}" ${validRoute(a) ? "" : "disabled"}><span class="mw-status" data-severity="${escape(a.severity || "warning")}"></span><span class="mw-item-text"><strong>${escape(__(a.label || "Attention"))}</strong><small>${escape(a.description || "")}</small></span>${validRoute(a) ? `<span class="mw-open-label">${escape(__("Open"))}</span>` : ""}</button>`).join("");
        const analyticsMarkup = analytics.map(a => `<div class="eb-analytics-row" role="listitem"><span>${escape(__(a.label || ""))}</span><div class="eb-analytics-track"><div class="eb-analytics-fill" style="width:${Math.min(100, 100 * Number(a.value) / maximum).toFixed(2)}%"></div></div><strong>${escape(a.display_value ?? a.value)}</strong></div>`).join("");
        window.experiencePageComponents?.invalidate(root);
        root.html(`<header class="mw-header mw-workspace-header qorg-wp-header" data-page-section="Header"><div class="qorg-wp-identity"><span class="qorg-wp-icon" aria-hidden="true">${icon("dashboard")}</span><div class="mw-header-copy"><span class="mw-eyebrow">${escape(__("Organization snapshot"))}</span><h2>${escape(__("Executive Brief"))}</h2><p>${escape(data.company || __("Permitted records"))} · ${escape(data.profile || __("Standard experience"))}</p><button type="button" class="mw-attention-summary" data-jump-attention ${showAttention && attention.length ? "" : "disabled"}>${escape(attention.length ? `${attention.length} ${__("items need attention")}` : __("No attention items are currently visible."))}</button></div></div><small>${escape(__("Updated"))}: ${escape(data.generated_at ? frappe.datetime.str_to_user(data.generated_at) : "")}</small>${quickActions.length ? `<nav class="eb-native-actions mw-quick-actions" aria-label="${escape(__("Quick actions"))}">${quickActions.map((m,i) => `<button type="button" data-quick-index="${i}">${icon(metricIcons[m.key] || "project")}<span>${escape(__(m.label))}</span></button>`).join("")}</nav>` : ""}</header>
        ${showMetrics ? `<section class="eb-metrics" data-page-section="KPI Cards"><div class="mw-panel-head"><h3>${escape(__("Key indicators"))}</h3></div><div class="mw-cards experience-executive-metrics">${metricMarkup || `<p class="eb-empty">${escape(__("No indicators are available for the current permissions."))}</p>`}</div></section>` : ""}
        ${(showAttention || settings.executive_show_analytics === true) ? `<div class="eb-grid ${!(showAttention && settings.executive_show_analytics === true) ? "eb-single" : ""}">${showAttention ? `<section class="mw-panel eb-panel experience-executive-attention" data-page-section="Needs Attention"><div class="mw-panel-head"><h3>${escape(__("Needs attention"))}</h3><span>${attention.length}</span></div><div class="mw-items">${attentionMarkup || `<p class="eb-empty">${escape(__("No attention items are currently visible."))}</p>`}</div></section>` : ""}
        ${settings.executive_show_analytics === true ? `<section class="mw-panel eb-panel experience-analytics-panel" data-page-section="analytics"><div class="mw-panel-head"><h3>${escape(__("Current indicator distribution"))}</h3></div>${analyticsMarkup ? `<div role="list">${analyticsMarkup}</div>` : `<p class="eb-empty">${escape(__("No current indicator data available."))}</p>`}</section>` : ""}</div>` : ""}
        <footer class="eb-footer">${escape(__(data.explainability?.comparison_status || ""))} ${escape(__(data.explainability?.trend_status || ""))}</footer>`);
        const cols = Math.max(1, Math.min(4, Number(settings.page_card_columns) || 4));
        root.find(".experience-executive-metrics").css("--mw-columns", cols);
        root.toggleClass("mw-compact", settings.page_density === "Compact");
        window.experiencePageComponents?.mount(root, "executive-brief", {company: selectedCompany});
        root.find("[data-quick-index]").on("click", function () { navigate(quickActions[Number(this.dataset.quickIndex)]); });
        root.find("[data-kind]").on("click", function () {
            const list = this.dataset.kind === "metric" ? metrics : attention;
            navigate(list[Number(this.dataset.index)]);
        });
        root.find("[data-jump-attention]").on("click", () => root.find(".experience-executive-attention")[0]?.scrollIntoView({behavior: "smooth", block: "start"}));
    }
    async function load(silent = false) {
        if (disposed) return;
        if (loading) { refreshQueued = true; return; }
        loading = true;
        const request = ++generation;
        if (!silent || !latest) { window.experiencePageComponents?.invalidate(root); root.html(`<div class="mw-empty" role="status">${escape(__("Loading executive brief"))}</div>`); }
        try {
            const response = await frappe.call({method: "qorg.qorg.experience.executive_brief.get_executive_brief", args: selectedCompany ? {company: selectedCompany} : {}});
            if (!disposed && request === generation) render(response.message || {});
        } catch (error) {
            if (!disposed && request === generation) {
                if (latest) { root.find(".eb-refresh-alert").remove(); $("<p class=\"mw-partial eb-refresh-alert\" role=\"alert\"></p>").text(__("Refresh failed; showing previously loaded results.")).prependTo(root); }
                else root.html(`<div class="mw-empty" role="alert">${escape(__("Executive brief is unavailable"))}</div>`);
            }
        } finally {
            loading = false;
            if (refreshQueued && !disposed) { refreshQueued = false; if (document.visibilityState === "visible" && $(wrapper).is(":visible")) load(true); }
        }
    }
    function scheduleRefresh(settings) {
        if (refreshTimer) clearTimeout(refreshTimer);
        const seconds = Math.max(60, Math.min(3600, Number(settings?.page_refresh_seconds) || 300));
        refreshTimer = setTimeout(() => {
            if (disposed) return;
            if (document.visibilityState === "visible" && $(wrapper).is(":visible")) load(true);
            else scheduleRefresh(settings);
        }, seconds * 1000);
    }
    page.set_primary_action(__("Refresh"), () => load(), "refresh");
    $(wrapper).on("show.executive_brief", () => load(Boolean(latest)));
    const onVisibility = () => { if (document.visibilityState === "visible" && $(wrapper).is(":visible")) load(Boolean(latest)); };
    document.addEventListener("visibilitychange", onVisibility);
    $(wrapper).on("remove.executive_brief", () => {
        disposed = true;
        generation++;
        if (refreshTimer) clearTimeout(refreshTimer);
        document.removeEventListener("visibilitychange", onVisibility);
        window.experiencePageComponents?.invalidate(root);
    });
    load();
};
