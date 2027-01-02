(() => {
    "use strict";

    const CACHE_KEY = "qorg-theme-runtime-v1.5";
    const root = document.documentElement;
    // Standalone print is a document, not a themed application surface.
    // Its own Print Settings, Letter Head and Print Format control appearance.
    if (window.location.pathname.replace(/\/+$/, "") === "/printview") {
        root.dataset.qorgScope = "print";
        return;
    }
    let paletteFrame = null;
    let paletteTimer = null;
    let activeConfig = null;

    function hasDeskShell() {
        const body = document.body;
        return !!body && (
            body.classList.contains("desktop-page") ||
            body.classList.contains("desk-page") ||
            !!document.querySelector("#page-desktop, .layout-side-section, .desk-sidebar, .body-sidebar")
        );
    }

    function resolveScope() {
        const path = window.location.pathname.replace(/\/+$/, "") || "/";
        const deskPath = path === "/app" || path.startsWith("/app/") ||
            path === "/desk" || path.startsWith("/desk/");
        if (deskPath) return "desk";
        // Native Website pages can use a layout-side-section for a public
        // sidebar; it must not turn Web Forms into Desk themed surfaces.
        if (document.querySelector('[data-doctype="Web Form"], .web-form-container, .web-list-container, .qorg-portal, .qorg-page-shell')) return "web";
        return hasDeskShell() ? "desk" : "web";
    }

    function syncRuntimeScope(config = activeConfig) {
        const scope = resolveScope();
        root.dataset.qorgScope = scope;
        root.dataset.qorgThemeMode = scope === "web"
            ? resolveWebsiteThemeMode(config || {})
            : "desk";
        return scope;
    }

    // Correct stale Web -> Desk state before cached configuration or async
    // configuration loading runs. Route listeners below keep it synchronized.
    syncRuntimeScope();

    function releaseFirstPaint() {
        root.dataset.qorgThemeBoot = "ready";
    }

    const kebab = (value) => value.replaceAll("_", "-");
    const px = (value) => `${Math.max(0, Number(value) || 0)}px`;

    function declaration(entries, prefix, namespace = "") {
        return Object.entries(entries || {})
            .filter(([key]) => key.startsWith(prefix))
            .map(([key, value]) => `--qorg-${namespace}${kebab(key.slice(prefix.length))}:${value}`)
            .join(";");
    }

    function sizeDeclarations(sizes) {
        return Object.entries(sizes || {})
            .map(([key, value]) => `--qorg-${kebab(key)}:${key === "native_surface_shadow" ? Math.max(0, Math.min(20, Number(value) || 0)) : px(value)}`)
            .join(";");
    }

    function assignPalette(selector) {
        document.querySelectorAll(selector).forEach((element, index) => {
            element.dataset.qorgPalette = String((index % 4) + 1);
        });
    }

    const PALETTE_WIDGET_SELECTOR = [
        ".widget.number-widget-box",
        ".number-card",
        ".number-card-container .widget",
        ".widget.shortcut-widget-box",
        ".shortcut-widget-box",
        ".shortcut-widget"
    ].join(", ");

    function assignWidgetPalettes() {
        assignPalette(".widget.number-widget-box, .number-card, .number-card-container .widget");
        assignPalette(".widget.shortcut-widget-box, .shortcut-widget-box, .shortcut-widget");
    }

    function nodeContainsPaletteWidget(node) {
        return node?.nodeType === Node.ELEMENT_NODE && (
            node.matches?.(PALETTE_WIDGET_SELECTOR) ||
            !!node.querySelector?.(PALETTE_WIDGET_SELECTOR)
        );
    }

    function scheduleWidgetPalettes() {
        if (resolveScope() !== "desk") return;
        if (paletteFrame !== null) cancelAnimationFrame(paletteFrame);
        clearTimeout(paletteTimer);

        paletteFrame = requestAnimationFrame(() => {
            paletteFrame = null;
            assignWidgetPalettes();
        });
        paletteTimer = window.setTimeout(assignWidgetPalettes, 250);
    }

    function installRuntimeObserver() {
        if (!document.body || document.body.dataset.qorgRuntimeObserver === "1") return;
        document.body.dataset.qorgRuntimeObserver = "1";

        new MutationObserver((records) => {
            const deskMounted = resolveScope() === "desk";
            if (root.dataset.qorgScope !== "desk" && deskMounted) {
                syncRouteRuntime();
                return;
            }
            if (resolveScope() !== "desk") return;

            const hasNewWidgets = records.some((record) =>
                [...record.addedNodes].some(nodeContainsPaletteWidget)
            );
            if (hasNewWidgets) scheduleWidgetPalettes();
        }).observe(document.body, {
            attributes: true,
            attributeFilter: ["class"],
            childList: true,
            subtree: true
        });
    }

    function resolveWebsiteThemeMode(config) {
        const configured = String(config?.user_theme_mode || "Light").toLowerCase();
        if (configured === "dark" || configured === "light") return configured;
        if (configured === "automatic") {
            return window.matchMedia?.("(prefers-color-scheme: dark)")?.matches ? "dark" : "light";
        }
        return "light";
    }

    function render(config) {
        const theme = config?.theme;
        if (!theme) return;

        const colors = theme.colors || {};
        const sizes = theme.sizes || {};
        document.documentElement.dataset.qorgJourneyShowSummary = String(theme.journey_show_summary ?? 1);
        const style = document.getElementById("qorg-theme-runtime") || document.head.appendChild(
            Object.assign(document.createElement("style"), {id: "qorg-theme-runtime"})
        );
        const shared = `--qorg-brand-primary:${theme.primary_color};--qorg-brand-secondary:${theme.secondary_color};${sizeDeclarations(sizes)};${declaration(colors, "journey_", "journey-")}`;
        const deskLight = declaration(colors, "desk_light_");
        const deskDark = declaration(colors, "desk_dark_");
        const navLight = declaration(colors, "light_");
        const navDark = declaration(colors, "dark_");
        const webLight = declaration(colors, "web_light_");
        const webDark = declaration(colors, "web_dark_");
        activeConfig = config;
        syncRuntimeScope(config);
        style.textContent = `
:root{${shared}}
[data-qorg-scope="desk"]{${deskLight};${navLight}}
[data-qorg-scope="desk"][data-theme="light"]{${deskLight};${navLight}}
[data-qorg-scope="desk"][data-theme="dark"]{${deskDark};${navDark}}
[data-qorg-scope="web"]{${webLight};${navLight}}
[data-qorg-scope="web"][data-qorg-theme-mode="light"]{${webLight};${navLight}}
[data-qorg-scope="web"][data-qorg-theme-mode="dark"]{${webDark};${navDark}}
@media (prefers-color-scheme:dark){
 [data-qorg-scope="desk"]:not([data-theme="light"]):not([data-theme="dark"]){${deskDark};${navDark}}
}`;
        root.dataset.qorgThemeRuntime = "1";
        scheduleWidgetPalettes();
        requestAnimationFrame(releaseFirstPaint);
    }



    function findQueryReportCheckArea(report) {
        const controls = (report.filters || [])
            .map((control) => control?.wrapper || control?.$wrapper?.get?.(0))
            .filter(Boolean);

        if (!controls.length) return null;

        const firstTop = controls[0].getBoundingClientRect().top;
        const nextRow = controls.find((element) => {
            const rect = element.getBoundingClientRect();
            return rect.height > 0 && rect.top > firstTop + 4;
        });

        return nextRow || controls.find((element) => getComputedStyle(element).display === "none") || null;
    }

    function installQueryReportCollapseCompatibility() {
        const prototype = window.frappe?.views?.QueryReport?.prototype;
        if (!prototype || prototype.__qorgCollapseCompatibility) return !!prototype;

        const original = prototype.toggle_filter_visiblity;
        if (typeof original !== "function") return false;

        prototype.toggle_filter_visiblity = function (...args) {
            if (!this.check_filter_area?.css) {
                const element = findQueryReportCheckArea(this);
                if (element && window.jQuery) this.check_filter_area = window.jQuery(element);
            }

            if (!this.check_filter_area?.css) {
                console.warn("Q Org: Query Report collapse area is unavailable; preserving report filters.");
                return;
            }

            return original.apply(this, args);
        };

        prototype.__qorgCollapseCompatibility = true;
        return true;
    }

    function installQueryReportChartCompatibility() {
        const prototype = window.frappe?.views?.QueryReport?.prototype;
        if (!prototype || prototype.__qorgChartCompatibility) return !!prototype;

        const original = prototype.render_chart;
        if (typeof original !== "function") return false;

        prototype.render_chart = function (...args) {
            const pageMain = this.page?.main?.[0] || this.page?.wrapper?.[0];
            const chartHost = pageMain?.querySelector?.(
                ".report-chart, .chart-wrapper, .chart-container, .frappe-chart, [data-chart]"
            );
            const chartWidth = chartHost?.getBoundingClientRect?.().width;
            const pageWidth = pageMain?.getBoundingClientRect?.().width;
            const width = Number.isFinite(chartWidth) ? chartWidth : pageWidth;

            if (!Number.isFinite(width) || width < 160) {
                clearTimeout(this.__qorgChartRetryTimer);
                const retries = Number(this.__qorgChartRetries || 0);
                if (retries < 16) {
                    this.__qorgChartRetries = retries + 1;
                    this.__qorgChartRetryTimer = window.setTimeout(() => this.render_chart(...args), 75);
                    return;
                }
            }

            this.__qorgChartRetries = 0;
            return original.apply(this, args);
        };

        prototype.__qorgChartCompatibility = true;
        return true;
    }

    function scheduleQueryReportCompatibility() {
        let attempts = 0;
        const install = () => {
            attempts += 1;
            const collapseReady = installQueryReportCollapseCompatibility();
            const chartReady = installQueryReportChartCompatibility();
            if (!(collapseReady && chartReady) && attempts < 40) {
                window.setTimeout(() => requestAnimationFrame(install), 50);
            }
        };
        requestAnimationFrame(install);
    }

    function load() {
        const request = window.qorgUIConfiguration?.load
            ? window.qorgUIConfiguration.load()
            : Promise.resolve().then(() => frappe.call({
                method: "qorg.qorg.design_system.api.get_ui_configuration", type: "GET"
            })).then(response => response.message || {});
        return request
            .then(config => {
                render(config);
                try { localStorage.setItem(CACHE_KEY, JSON.stringify(config)); } catch (_) {}
            })
            .catch((error) => {
                console.error("Q Org: unable to load theme configuration.", error);
                releaseFirstPaint();
            });
    }

    try {
        const cached = window.qorgUIConfiguration?.initial || JSON.parse(localStorage.getItem(CACHE_KEY) || "null");
        if (cached?.theme) render(cached);
    } catch (_) {
        try { localStorage.removeItem(CACHE_KEY); } catch (_) {}
    }
    scheduleQueryReportCompatibility();

    if (window.frappe?.after_ajax) frappe.after_ajax(() => {
        load();
        scheduleWidgetPalettes();
        scheduleQueryReportCompatibility();
    });
    else if (window.frappe?.call) load();
    else releaseFirstPaint();

    // Safety release only: a network or framework startup failure must not keep
    // the affected controls hidden indefinitely.
    window.setTimeout(() => {
        if (root.dataset.qorgThemeBoot !== "ready") releaseFirstPaint();
    }, 4000);

    function syncRouteRuntime() {
        syncRuntimeScope();
        scheduleWidgetPalettes();
    }

    function installHistoryScopeSync() {
        if (window.history.__qorgScopeSyncInstalled) return;
        ["pushState", "replaceState"].forEach((method) => {
            const original = window.history[method];
            if (typeof original !== "function") return;
            window.history[method] = function (...args) {
                const result = original.apply(this, args);
                queueMicrotask(syncRouteRuntime);
                return result;
            };
        });
        Object.defineProperty(window.history, "__qorgScopeSyncInstalled", {
            value: true,
            configurable: false,
            enumerable: false,
            writable: false
        });
    }

    installHistoryScopeSync();
    installRuntimeObserver();
    syncRouteRuntime();
    window.addEventListener("hashchange", syncRouteRuntime);
    window.addEventListener("popstate", syncRouteRuntime);
    window.addEventListener("pageshow", syncRouteRuntime);
    window.matchMedia?.("(prefers-color-scheme: dark)")?.addEventListener?.("change", syncRouteRuntime);

    if (window.frappe?.router?.on) {
        frappe.router.on("change", () => {
            syncRouteRuntime();
            scheduleQueryReportCompatibility();
        });
    }
})();
