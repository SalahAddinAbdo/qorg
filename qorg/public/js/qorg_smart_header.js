(() => {
    "use strict";
    const ROOT_ID = "qorg-smart-header-actions";
    let pending = false;

    function navbar() { return document.querySelector("header.navbar, nav.navbar, .navbar"); }
    function deskReady() { return window.frappe && frappe.session?.user && frappe.session.user !== "Guest" && navbar(); }
    function icon(name) { return frappe.utils?.icon ? frappe.utils.icon(name, "sm") : ""; }
    function getStandardSearch() {
        if (window.qorgAwesomeBarInstance) return window.qorgAwesomeBarInstance;
        const AwesomeBar = frappe.search?.AwesomeBar;
        if (typeof AwesomeBar !== "function") return null;
        const instance = new AwesomeBar();
        instance.setup();
        window.qorgAwesomeBarInstance = instance;
        return instance;
    }
    function openStandardSearch() {
        const instance = getStandardSearch();
        if (!instance) return false;
        instance.open?.();
        if (!instance.is_open?.() && typeof instance.search_modal?.modal === "function") {
            instance.search_modal.modal("show");
        }
        window.setTimeout(() => {
            const modal = instance.search_modal?.[0];
            modal?.querySelector("#navbar-search")?.focus();
        }, 0);
        return true;
    }
    function button(id, label, iconName, handler) {
        const node = document.createElement("button");
        node.type = "button"; node.className = "qorg-smart-header__action btn-reset";
        node.dataset.qorgHeaderAction = id; node.setAttribute("aria-label", __(label)); node.title = __(label);
        node.innerHTML = `${icon(iconName)}<span>${frappe.utils.escape_html(__(label))}</span>`;
        node.addEventListener("click", handler); return node;
    }
    function themeControl() {
        const select = document.createElement("select");
        select.className = "qorg-smart-header__theme form-control"; select.setAttribute("aria-label", __("Theme"));
        for (const [value, label] of [["Automatic", "System"], ["Light", "Light"], ["Dark", "Dark"]]) {
            const option = document.createElement("option"); option.value = value; option.textContent = __(label); select.appendChild(option);
        }
        const current = frappe.boot?.user?.desk_theme || "Automatic";
        select.value = ["Light", "Dark", "Automatic"].includes(current) ? current : "Automatic";
        select.addEventListener("change", async () => {
            select.disabled = true;
            try {
                await frappe.call({method: "frappe.core.doctype.user.user.switch_theme", args: {theme: select.value}});
                window.location.reload();
            } catch (error) {
                console.error("Q Org: standard Frappe theme switch failed.", error);
                frappe.show_alert({message: __("Theme could not be changed."), indicator: "red"});
                select.disabled = false;
            }
        });
        return select;
    }
    function resolveAnchor(bar) { return bar?.querySelector(".navbar-nav:last-child, .notification, .dropdown-navbar-user") || null; }
    function mount() {
        pending = false; if (!deskReady()) return;
        const bar = navbar(); const anchor = resolveAnchor(bar); const isMobile = matchMedia("(max-width: 767px)").matches;
        let root = document.getElementById(ROOT_ID);
        if (!root) { root = document.createElement("div"); root.id = ROOT_ID; root.className = "qorg-smart-header"; root.setAttribute("role", "group"); root.setAttribute("aria-label", __("Workspace actions")); }
        if (anchor?.parentElement) anchor.parentElement.insertBefore(root, anchor); else bar.appendChild(root);
        const controls = [];
        if (!standardSearchControl(bar)) controls.push(button("search", "Search", "search", openStandardSearch));
        if (!isMobile) controls.push(
            button("new", "New", "add", () => window.qorgQuickCreateAction?.open?.()),
            button("open", "Open", "folder-open", () => window.qorgOpenAction?.open?.()),
            button("language", "Language", "language", () => window.qorgLanguageAction?.open?.()),
            themeControl(),
        );
        root.replaceChildren(...controls); root.hidden = !controls.length;
    }
    function schedule() { if (pending) return; pending = true; requestAnimationFrame(mount); }
    frappe.router?.on?.("change", schedule);
    window.addEventListener("qorg-action-rail-ready", schedule);
    const mobileQuery = matchMedia("(max-width: 767px)"); mobileQuery.addEventListener?.("change", schedule);
    frappe.realtime?.on?.("qorg_experience_config_changed", () => {
        window.qorgQuickCreateAction?.refresh?.(); window.qorgOpenAction?.refresh?.(); window.qorgLanguageAction?.refresh?.(); schedule();
    });
    if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", schedule, {once: true}); else schedule();
    window.qorgSmartHeader = {render: schedule, openSearch: openStandardSearch};
})();
