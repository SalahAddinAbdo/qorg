(() => {
    "use strict";

    const NAMESPACE = ".qorgNativeHome";
    const SHELL_ID = "qorg-home-shell";
    const OWNER = "qorg-native-home-v21";
    const ROOT_CLASS = "qorg-home-active";
    const KNOWN_GRID_SELECTORS = [
        ".desktop-apps", ".apps-container", ".app-list", ".app-list-container",
        ".app-grid", ".desktop-icons", ".desktop-list", "[data-apps-container]",
    ].join(", ");
    let active = null;
    let configPromise = null;
    let generation = 0;

    const escape = (value) => window.frappe?.utils?.escape_html
        ? frappe.utils.escape_html(String(value ?? ""))
        : String(value ?? "").replace(/[&<>"']/g, (character) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[character]));
    const bool = (value, fallback = true) => value === undefined || value === null || value === "" ? fallback : ![0,"0",false,"false"].includes(value);
    const number = (value, fallback, minimum, maximum) => Math.min(maximum, Math.max(minimum, Number(value) || fallback));

    function unwrap(value) {
        if (!value) return null;
        if (value.nodeType === 1) return value;
        if (value.jquery) return value.get(0) || null;
        if (Array.isArray(value)) return unwrap(value[0]);
        return null;
    }

    function desktopRoot(desktop) {
        const candidates = [
            desktop?.page, desktop?.page?.wrapper, desktop?.page?.main, desktop?.page?.body,
            desktop?.$page, desktop?.wrapper, desktop?.parent,
        ].map(unwrap).filter(Boolean);
        for (const candidate of candidates) {
            const root = candidate.closest?.(".page-container") || candidate;
            if (root?.isConnected) return root;
        }
        return document.querySelector("#page-desktop, .page-container[data-page-route='desktop'], .desktop-page:not(.hide)");
    }

    function visible(element) {
        return Boolean(element?.isConnected && element.getClientRects().length && getComputedStyle(element).display !== "none");
    }

    function appAnchors(scope) {
        const selector = "a.desktop-icon, .desktop-icon a[href], a[data-logo], a[data-id], a[href], button[data-route]";
        return [...scope.querySelectorAll(selector)].filter((element) => {
            if (!visible(element) || element.closest(`#${SHELL_ID}, .navbar, .dropdown-menu`)) return false;
            const isDesktopIcon = element.matches(".desktop-icon, [data-logo], [data-id]") || Boolean(element.closest(".desktop-icon"));
            const media = element.querySelector("img, svg, .app-icon, .desktop-icon, .app-logo, [style*='background-image']");
            const label = (element.dataset.label || element.getAttribute("aria-label") || element.getAttribute("title") || element.querySelector(".desktop-icon-name,.app-title,.app-name,.title")?.textContent || element.textContent || "").trim();
            return Boolean((isDesktopIcon || media) && label && label.length < 100);
        });
    }

    function sourceGrid(root) {
        const known = [...root.querySelectorAll(KNOWN_GRID_SELECTORS)].find((element) => visible(element) && appAnchors(element).length >= 2);
        if (known) return known;
        const anchors = appAnchors(root);
        if (anchors.length < 2) return null;
        const counts = new Map();
        for (const anchor of anchors) {
            let node = anchor.parentElement;
            for (let depth = 0; node && node !== root && depth < 4; depth += 1, node = node.parentElement) {
                counts.set(node, (counts.get(node) || 0) + 1);
            }
        }
        return [...counts.entries()]
            .filter(([, count]) => count >= 2)
            .sort((a, b) => b[1] - a[1] || a[0].querySelectorAll("*").length - b[0].querySelectorAll("*").length)[0]?.[0] || null;
    }

    function appsFromGrid(grid) {
        const seen = new Set();
        return appAnchors(grid).map((anchor) => {
            const href = anchor.getAttribute("href") || anchor.dataset.route || "";
            const label = (anchor.getAttribute("aria-label") || anchor.querySelector(".app-title,.app-name,.desktop-icon-name,.title")?.textContent || anchor.textContent || "").trim();
            const key = `${href}|${label}`;
            if (!label || seen.has(key)) return null;
            seen.add(key);
            const image = anchor.dataset.logo || anchor.querySelector("img")?.getAttribute("src") || "";
            const iconName = anchor.dataset.icon || "";
            const icon = image
                ? `<img src="${escape(image)}" alt="">`
                : (anchor.querySelector("svg,.app-icon,.app-logo")?.outerHTML || (iconName && window.frappe?.utils?.icon ? frappe.utils.icon(iconName, "lg") : ""));
            return {href, label, icon};
        }).filter(Boolean);
    }

    function configuration() {
        if (!configPromise) {
            configPromise = frappe.call({
                method: "qorg.qorg.experience.api.get_effective_experience",
                type: "GET",
            }).then((response) => response.message || null).catch(() => null);
        }
        return configPromise;
    }

    function options(config) {
        const source = config?.desktop_home || {};
        return {
            enabled: bool(source.desktop_home_enabled),
            layout: source.desktop_home_layout || "Executive",
            backdrop: source.desktop_home_backdrop || "Silk",
            strength: source.desktop_home_color_strength || "Subtle",
            showPhoto: bool(source.desktop_home_show_photo), showCompany: bool(source.desktop_home_show_company),
            showSearch: bool(source.desktop_home_show_search), hideNavbarSearch: bool(source.desktop_home_hide_navbar_search),
            showAttention: bool(source.desktop_home_show_attention), metricLimit: number(source.desktop_home_metric_limit,4,1,6),
            showQuickActions: bool(source.desktop_home_show_quick_actions), quickActionLimit: number(source.desktop_home_quick_action_limit,6,1,8),
            appColumns: number(source.desktop_home_app_columns,4,3,6), tabletColumns: number(source.desktop_home_tablet_columns,3,2,4),
            mobileColumns: number(source.desktop_home_mobile_columns,2,1,3),
        };
    }

    function person() {
        const info = frappe.boot?.user_info?.[frappe.session.user] || {};
        const name = frappe.boot?.user?.full_name || info.fullname || frappe.session.user || "";
        return {name, image: frappe.boot?.user?.user_image || info.image || info.user_image || ""};
    }
    function greeting() { const hour = new Date().getHours(); return hour < 12 ? __("Good morning") : hour < 18 ? __("Good afternoon") : __("Good evening"); }
    function company(config) { return config?.company || frappe.defaults?.get_default?.("company") || ""; }
    function icon(item) { return window.frappe?.utils?.icon ? frappe.utils.icon(item.icon || "octicon-plus", "sm") : "+"; }

    function metrics(config, settings) {
        if (!settings.showAttention) return "";
        const labels = {todo:__("Assigned to me"),workflow:__("Awaiting action"),budget_alerts:__("Budget alerts"),project_deliverables:__("Deliverables"),project_activities:__("Project activities"),evaluation_assignments:__("Evaluations"),overdue:__("Overdue"),returned:__("Returned")};
        const counts = config?.attention?.provider_counts || config?.attention?.counts || {};
        let rows = Object.entries(counts);
        if (!rows.length) rows = [["attention",config?.attention?.total || 0],["visible",config?.attention?.visible || 0]];
        rows = rows.slice(0, settings.metricLimit);
        return `<section class="qorg-home-section"><div class="qorg-home-section__head"><div><span>${escape(__("At a glance"))}</span><h2>${escape(__("My work"))}</h2></div></div><div class="qorg-home-metrics__grid">${rows.map(([key,value],index)=>`<article class="qorg-home-metric" data-tone="${["primary","warning","success","neutral"][index%4]}"><strong>${Number(value)||0}</strong><span>${escape(labels[key] || key.replace(/_/g," "))}</span></article>`).join("")}</div></section>`;
    }

    function quickActions(config, settings) {
        if (!settings.showQuickActions) return "";
        const rows = (config?.quick_actions || []).slice(0, settings.quickActionLimit);
        if (!rows.length) return "";
        return `<section class="qorg-home-section"><div class="qorg-home-section__head"><div><span>${escape(__("Work faster"))}</span><h2>${escape(__("Quick actions"))}</h2></div></div><div class="qorg-home-actions__grid">${rows.map((item)=>`<button type="button" class="qorg-home-action" data-doctype="${escape(item.doctype || item.reference_doctype || "")}" data-route="${escape(item.route || item.url || "")}"><span class="qorg-home-action__icon">${icon(item)}</span><span><strong>${escape(item.label || item.title || item.doctype || __("Open"))}</strong><small>${escape(item.description || __("Create or open"))}</small></span><span class="qorg-home-action__arrow">↗</span></button>`).join("")}</div></section>`;
    }

    function appCards(apps) {
        return apps.map((app)=>`<a class="qorg-home-app-card" href="${escape(app.href)}">${app.icon}<span>${escape(app.label)}</span></a>`).join("");
    }

    function shell(config, settings, apps) {
        const current = person();
        const initials = current.name.split(/\s+/).slice(0,2).map((part)=>part[0] || "").join("");
        const avatar = settings.showPhoto && current.image ? `<img class="qorg-home-avatar" src="${escape(current.image)}" alt="">` : `<span class="qorg-home-avatar qorg-home-avatar--initials">${escape(initials)}</span>`;
        const search = settings.showSearch ? `<button type="button" class="qorg-home-search"><span aria-hidden="true">⌕</span><span>${escape(__("Search documents, reports, and actions"))}</span><kbd>Ctrl K</kbd></button>` : "";
        return `<main id="${SHELL_ID}" data-qorg-owner="${OWNER}" class="qorg-home" data-layout="${escape(settings.layout.toLowerCase())}" data-backdrop="${escape(settings.backdrop.toLowerCase())}" data-strength="${escape(settings.strength.toLowerCase())}"><section class="qorg-home-welcome"><div class="qorg-home-welcome__identity">${avatar}<div><span class="qorg-home-eyebrow">${escape(__("Your workspace"))}</span><h1>${escape(greeting())}, <strong>${escape(current.name)}</strong></h1>${settings.showCompany && company(config) ? `<p>${escape(company(config))}</p>` : ""}</div></div>${search}</section>${metrics(config,settings)}${quickActions(config,settings)}<section class="qorg-home-section qorg-home-applications"><div class="qorg-home-section__head"><div><span>${escape(__("Browse"))}</span><h2>${escape(__("Applications"))}</h2></div></div><div class="qorg-home-app-grid">${appCards(apps)}</div></section></main>`;
    }

    function cleanup() {
        if (!active) return;
        active.sourceGrid.hidden = false;
        active.root.removeAttribute("data-qorg-home-root");
        document.getElementById(SHELL_ID)?.remove();
        document.documentElement.classList.remove(ROOT_CLASS,"qorg-home-hide-navbar-search");
        active = null;
    }

    function bind(shellElement) {
        shellElement.querySelector(".qorg-home-search")?.addEventListener("click",()=>{
            const input = document.querySelector(".search-bar input,[data-target='navbar-search'],.awesomebar input,input#navbar-search");
            if (input) { input.focus(); input.click(); } else document.dispatchEvent(new KeyboardEvent("keydown",{key:"k",code:"KeyK",ctrlKey:true,bubbles:true}));
        });
        shellElement.querySelectorAll(".qorg-home-action").forEach((button)=>button.addEventListener("click",()=>{
            if (button.dataset.doctype) { frappe.new_doc(button.dataset.doctype); return; }
            if (button.dataset.route) frappe.set_route(button.dataset.route.replace(/^#?\/?(?:app|desk)\//,"").split("/").filter(Boolean));
        }));
    }

    async function enhance(desktop) {
        const token = ++generation;
        cleanup();
        const root = desktopRoot(desktop);
        if (!root || frappe.session?.user === "Guest") return;
        await new Promise((resolve)=>requestAnimationFrame(()=>requestAnimationFrame(resolve)));
        if (token !== generation) return;
        const grid = sourceGrid(root);
        if (!grid) return;
        const apps = appsFromGrid(grid);
        if (apps.length < 2) return;
        const config = await configuration();
        if (!config || token !== generation) return;
        const settings = options(config);
        if (!settings.enabled) return;
        root.insertAdjacentHTML("afterbegin", shell(config,settings,apps));
        const shellElement = root.querySelector(`#${SHELL_ID}`);
        if (!shellElement) return;
        grid.hidden = true;
        root.dataset.qorgHomeRoot = "1";
        shellElement.style.setProperty("--qorg-home-app-columns",settings.appColumns);
        shellElement.style.setProperty("--qorg-home-tablet-columns",settings.tabletColumns);
        shellElement.style.setProperty("--qorg-home-mobile-columns",settings.mobileColumns);
        active = {root,sourceGrid:grid,desktop};
        document.documentElement.classList.add(ROOT_CLASS);
        document.documentElement.classList.toggle("qorg-home-hide-navbar-search",settings.hideNavbarSearch && settings.showSearch);
        bind(shellElement);
    }

    function currentDesktopInstance() {
        return frappe.pages?.desktop?.desktop || frappe.pages?.desktop?.page?.desktop || null;
    }

    function enhanceRenderedDesktopFallback() {
        if (active || document.getElementById(SHELL_ID)) return;
        const root = document.querySelector("#page-desktop:not(.hide), .page-container[data-page-route='desktop']:not(.hide), .desktop-page:not(.hide)");
        if (!root || !sourceGrid(root)) return;
        enhance(currentDesktopInstance() || {page: root});
    }

    function register() {
        if (!window.jQuery) return;
        $(document).off(`desktop_screen${NAMESPACE}`).on(`desktop_screen${NAMESPACE}`,(event,payload)=>enhance(payload?.desktop));
        frappe.router?.on?.("change",()=>{ generation += 1; configPromise = null; cleanup(); requestAnimationFrame(enhanceRenderedDesktopFallback); });
        frappe.after_ajax?.(()=>requestAnimationFrame(enhanceRenderedDesktopFallback));
        if (currentDesktopInstance()) enhance(currentDesktopInstance());
        else requestAnimationFrame(()=>requestAnimationFrame(enhanceRenderedDesktopFallback));
    }

    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded",register,{once:true});
    else register();
})();
