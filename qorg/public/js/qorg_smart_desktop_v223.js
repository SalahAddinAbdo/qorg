(() => {
    "use strict";

    const ROOT_CLASS = "qorg-home-active";
    const OWNER = "qorg-native-home-v2";
    const SHELL_ID = "qorg-home-shell";
    const APP_SELECTORS = [
        ".desktop-container > .icons-container > .icons", ".desktop-container .icons",
        ".icons-container > .icons", ".apps-container", ".app-list", ".desktop-icons", ".desktop-list",
        "[data-apps-container]", ".app-list-container", ".app-switcher", ".app-grid",
    ].join(", ");
    let scheduled = false;
    let configPromise = null;
    let activeRoot = null;
    let gridPlaceholder = null;
    let movedGrid = null;
    let signature = "";
    window.qorgSmartDesktop = window.qorgSmartDesktop || {version: "2.2.3", loaded: true, attempts: 0, lastReason: "loaded"};
    document.documentElement.dataset.qorgSmartDesktop = "2.2.3";

    const escape = (value) => window.frappe?.utils?.escape_html
        ? frappe.utils.escape_html(String(value ?? ""))
        : String(value ?? "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));
    const bool = (value, fallback = true) => value === undefined || value === null || value === "" ? fallback : ![0, "0", false, "false"].includes(value);
    const number = (value, fallback, min, max) => Math.min(max, Math.max(min, Number(value) || fallback));
    const route = () => window.frappe?.get_route?.() || [];

    function visible(element) {
        return Boolean(element?.isConnected && element.getClientRects().length);
    }

    function appGrid(scope = document) {
        const nativeGrid = [...scope.querySelectorAll(APP_SELECTORS)].find((element) => {
            if (!visible(element) || element.closest(`#${SHELL_ID}`)) return false;
            return element.querySelectorAll(":scope > a, a, .app-icon, .desktop-icon, .app-card, img").length >= 2;
        });
        if (nativeGrid) return nativeGrid;
        if (scope === document && movedGrid && visible(movedGrid) && document.getElementById(SHELL_ID)) return movedGrid;
        return null;
    }

    function desktopContext() {
        const grid = appGrid();
        if (!grid || frappe.session?.user === "Guest") return null;
        const current = route();
        const path = location.pathname.replace(/\/+$/, "") || "/";
        const routeLooksRight = current.length === 0 || !current[0] || ["desktop", "apps"].includes(current[0]);
        if (!["/desk", "/app"].includes(path) && !routeLooksRight) return null;
        const root = grid.closest("#page-desktop, .page-container, #page-apps, .desktop-page, .apps-page") || grid.parentElement;
        return root ? {root, grid} : null;
    }

    async function configuration() {
        if (!configPromise) {
            configPromise = frappe.call({
                method: "qorg.qorg.experience.api.get_effective_experience",
                type: "GET",
            }).then((response) => response.message || null).catch(() => null);
        }
        return configPromise;
    }

    function greeting() {
        const hour = new Date().getHours();
        if (hour < 12) return __("Good morning");
        if (hour < 18) return __("Good afternoon");
        return __("Good evening");
    }

    function user() {
        const info = frappe.boot?.user_info?.[frappe.session.user] || {};
        return {
            name: frappe.boot?.user?.full_name || info.fullname || frappe.session.user || "",
            image: frappe.boot?.user?.user_image || info.image || info.user_image || "",
        };
    }

    function homeOptions(config) {
        const source = config.desktop_home || {};
        return {
            enabled: bool(source.desktop_home_enabled),
            layout: source.desktop_home_layout || "Executive",
            backdrop: source.desktop_home_backdrop || "Silk",
            strength: source.desktop_home_color_strength || "Subtle",
            showPhoto: bool(source.desktop_home_show_photo),
            showCompany: bool(source.desktop_home_show_company),
            showSearch: bool(source.desktop_home_show_search),
            hideNavbarSearch: bool(source.desktop_home_hide_navbar_search),
            showAttention: bool(source.desktop_home_show_attention),
            metricLimit: number(source.desktop_home_metric_limit, 4, 1, 6),
            showQuickActions: bool(source.desktop_home_show_quick_actions),
            quickActionLimit: number(source.desktop_home_quick_action_limit, 6, 1, 8),
            appColumns: number(source.desktop_home_app_columns, 4, 3, 6),
            tabletColumns: number(source.desktop_home_tablet_columns, 3, 2, 4),
            mobileColumns: number(source.desktop_home_mobile_columns, 2, 1, 3),
        };
    }

    function company(config) {
        return config.company || frappe.defaults?.get_default?.("company") || "";
    }

    function actionRoute(item) {
        if (item.route) return item.route;
        if (item.url) return item.url;
        if (item.reference_doctype) return `/app/${frappe.router.slug(item.reference_doctype)}/new`;
        if (item.doctype) return `/app/${frappe.router.slug(item.doctype)}`;
        return "";
    }

    function iconMarkup(item) {
        const icon = item.icon || "octicon-plus";
        if (window.frappe?.utils?.icon) return frappe.utils.icon(icon, "sm");
        return `<span aria-hidden="true">+</span>`;
    }

    function renderQuickActions(config, options) {
        if (!options.showQuickActions) return "";
        const items = (config.quick_actions || []).slice(0, options.quickActionLimit);
        if (!items.length) return "";
        return `<section class="qorg-home-section qorg-home-actions" aria-labelledby="qorg-home-actions-title">
            <div class="qorg-home-section__head"><div><span>${escape(__("Work faster"))}</span><h2 id="qorg-home-actions-title">${escape(__("Quick actions"))}</h2></div></div>
            <div class="qorg-home-actions__grid">${items.map((item) => {
                const label = item.label || item.title || item.reference_doctype || __("Open");
                const href = actionRoute(item);
                return `<button type="button" class="qorg-home-action" data-route="${escape(href)}" data-doctype="${escape(item.doctype || item.reference_doctype || "")}">
                    <span class="qorg-home-action__icon">${iconMarkup(item)}</span>
                    <span><strong>${escape(label)}</strong><small>${escape(item.description || __("Create or open"))}</small></span>
                    <span class="qorg-home-action__arrow" aria-hidden="true">↗</span>
                </button>`;
            }).join("")}</div>
        </section>`;
    }

    function metricEntries(config, options) {
        const counts = config.attention?.provider_counts || config.attention?.counts || {};
        const labels = {
            todo: __("Assigned to me"), workflow: __("Awaiting action"), budget_alerts: __("Budget alerts"),
            project_deliverables: __("Deliverables"), project_activities: __("Project activities"),
            evaluation_assignments: __("Evaluations"), overdue: __("Overdue"), returned: __("Returned"),
        };
        let entries = Object.entries(counts).filter(([, value]) => Number(value) >= 0);
        if (!entries.length) entries = [["attention", config.attention?.total || 0], ["visible", config.attention?.visible || 0]];
        return entries.slice(0, options.metricLimit).map(([key, value], index) => ({
            key, value: Number(value) || 0,
            label: labels[key] || key.replace(/_/g, " "),
            tone: ["primary", "warning", "success", "neutral"][index % 4],
        }));
    }

    function renderMetrics(config, options) {
        if (!options.showAttention) return "";
        const metrics = metricEntries(config, options);
        return `<section class="qorg-home-section qorg-home-metrics" aria-labelledby="qorg-home-metrics-title">
            <div class="qorg-home-section__head"><div><span>${escape(__("At a glance"))}</span><h2 id="qorg-home-metrics-title">${escape(__("My work"))}</h2></div></div>
            <div class="qorg-home-metrics__grid">${metrics.map((metric) => `<article class="qorg-home-metric" data-tone="${metric.tone}">
                <strong>${metric.value}</strong><span>${escape(__(metric.label))}</span>
            </article>`).join("")}</div>
        </section>`;
    }

    function renderShell(config, options) {
        const person = user();
        const organization = company(config);
        const photo = options.showPhoto && person.image
            ? `<img class="qorg-home-avatar" src="${escape(person.image)}" alt="">`
            : `<span class="qorg-home-avatar qorg-home-avatar--initials" aria-hidden="true">${escape(person.name.split(/\s+/).slice(0,2).map((part) => part[0] || "").join(""))}</span>`;
        const search = options.showSearch ? `<button type="button" class="qorg-home-search" aria-label="${escape(__("Search"))}">
            <span class="qorg-home-search__icon" aria-hidden="true">⌕</span><span>${escape(__("Search documents, reports, and actions"))}</span><kbd>Ctrl K</kbd>
        </button>` : "";
        return `<main id="${SHELL_ID}" class="qorg-home" data-qorg-owner="${OWNER}" data-layout="${escape(options.layout.toLowerCase())}" data-backdrop="${escape(options.backdrop.toLowerCase())}" data-strength="${escape(options.strength.toLowerCase())}">
            <section class="qorg-home-welcome">
                <div class="qorg-home-welcome__identity">${photo}<div><span class="qorg-home-eyebrow">${escape(__("Your workspace"))}</span>
                    <h1>${escape(greeting())}, <strong>${escape(person.name)}</strong></h1>
                    ${options.showCompany && organization ? `<p>${escape(organization)}</p>` : ""}
                </div></div>${search}
            </section>
            ${renderMetrics(config, options)}
            ${renderQuickActions(config, options)}
            <section class="qorg-home-section qorg-home-applications" aria-labelledby="qorg-home-applications-title">
                <div class="qorg-home-section__head"><div><span>${escape(__("Browse"))}</span><h2 id="qorg-home-applications-title">${escape(__("Applications"))}</h2></div></div>
                <div class="qorg-home-applications__mount"></div>
            </section>
        </main>`;
    }

    function cleanup() {
        if (movedGrid && gridPlaceholder?.parentNode) gridPlaceholder.parentNode.replaceChild(movedGrid, gridPlaceholder);
        else if (movedGrid && activeRoot?.isConnected) activeRoot.appendChild(movedGrid);
        movedGrid?.classList.remove("qorg-home-app-grid");
        movedGrid?.querySelectorAll(":scope > .qorg-home-app-card").forEach((node) => node.classList.remove("qorg-home-app-card"));
        document.getElementById(SHELL_ID)?.remove();
        document.querySelectorAll(`[data-qorg-owner='${OWNER}']`).forEach((node) => node.remove());
        document.documentElement.classList.remove(ROOT_CLASS, "qorg-home-hide-navbar-search");
        activeRoot?.removeAttribute("data-qorg-home-root");
        activeRoot = null; movedGrid = null; gridPlaceholder = null; signature = "";
    }

    function bind(shell) {
        shell.querySelector(".qorg-home-search")?.addEventListener("click", () => {
            const awesomeBar = frappe.ui?.toolbar?.awesome_bar;
            if (typeof awesomeBar?.show === "function") {
                awesomeBar.show();
                return;
            }
            const toolbarSearch = [...document.querySelectorAll(
                ".desktop-navbar .search-bar, .desktop-navbar [aria-label='Search'], " +
                ".navbar .search-bar, .navbar [aria-label='Search'], [data-target='navbar-search']"
            )].find((element) => element.getClientRects().length);
            if (toolbarSearch) {
                toolbarSearch.click();
                toolbarSearch.querySelector?.("input")?.focus();
                return;
            }
            frappe.ui?.keys?.trigger?.("ctrl+k");
        });
        shell.querySelectorAll("[data-route]").forEach((button) => button.addEventListener("click", () => {
            const doctype = button.dataset.doctype;
            if (doctype) { frappe.new_doc(doctype); return; }
            const target = button.dataset.route;
            if (!target) return;
            if (/^https?:\/\//.test(target)) location.href = target;
            else frappe.set_route(target.replace(/^#?\/?app\//, "").split("/").filter(Boolean));
        }));
    }

    function decorateApps(grid) {
        grid.classList.add("qorg-home-app-grid");
        [...grid.children].forEach((child) => child.classList.add("qorg-home-app-card"));
    }

    function render(context, config) {
        const options = homeOptions(config);
        window.qorgSmartDesktop.attempts += 1;
        if (!options.enabled) { window.qorgSmartDesktop.lastReason = "disabled-in-settings"; cleanup(); return; }
        const nextSignature = [context.root, context.grid, JSON.stringify(options), user().name, company(config)].map((value) => typeof value === "object" ? value : String(value)).join("|");
        if (activeRoot === context.root && movedGrid === context.grid && signature === nextSignature && document.getElementById(SHELL_ID)) return;
        cleanup();
        activeRoot = context.root; movedGrid = context.grid; signature = nextSignature;
        activeRoot.dataset.qorgHomeRoot = "1";
        gridPlaceholder = document.createComment("qorg-home-app-grid-placeholder");
        movedGrid.parentNode.insertBefore(gridPlaceholder, movedGrid);
        activeRoot.insertAdjacentHTML("afterbegin", renderShell(config, options));
        const shell = document.getElementById(SHELL_ID);
        decorateApps(movedGrid);
        shell.querySelector(".qorg-home-applications__mount").appendChild(movedGrid);
        shell.style.setProperty("--qorg-home-app-columns", options.appColumns);
        shell.style.setProperty("--qorg-home-tablet-columns", options.tabletColumns);
        shell.style.setProperty("--qorg-home-mobile-columns", options.mobileColumns);
        document.documentElement.classList.add(ROOT_CLASS);
        document.documentElement.classList.toggle("qorg-home-hide-navbar-search", options.hideNavbarSearch && options.showSearch);
        bind(shell);
        window.qorgSmartDesktop.lastReason = "rendered";
    }

    async function enhance() {
        scheduled = false;
        const context = desktopContext();
        if (!context) { window.qorgSmartDesktop.lastReason = "desktop-grid-not-found"; if (activeRoot) cleanup(); return; }
        const config = await configuration();
        if (!config) { window.qorgSmartDesktop.lastReason = "configuration-failed"; return; }
        const current = desktopContext();
        if (!current || current.grid !== context.grid) return;
        render(current, config);
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(enhance);
    }

    function ready(callback) {
        if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", callback, {once:true});
        else callback();
    }

    ready(schedule);
    frappe.after_ajax?.(schedule);
    frappe.router?.on?.("change", () => { configPromise = null; schedule(); });
    new MutationObserver((mutations) => {
        if (mutations.some((mutation) => [...mutation.addedNodes, ...mutation.removedNodes].some((node) => node.nodeType === 1 && (node.matches?.(APP_SELECTORS) || node.querySelector?.(APP_SELECTORS))))) schedule();
    }).observe(document.body, {childList:true, subtree:true});
})();
