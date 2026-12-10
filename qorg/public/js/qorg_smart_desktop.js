(() => {
    "use strict";

    const ROOT_CLASS = "qorg-smart-desktop-active";
    const HERO_ID = "qorg-smart-desktop-hero";
    let scheduled = false;
    let configPromise = null;

    const escape = (value) => window.frappe?.utils?.escape_html
        ? frappe.utils.escape_html(String(value ?? ""))
        : String(value ?? "").replace(/[&<>"']/g, (char) => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[char]));

    function route() {
        return window.frappe?.get_route?.() || [];
    }

    const APP_GRID_SELECTOR = [
        ".apps-container", ".app-list", ".desktop-icons", ".desktop-list",
        "[data-apps-container]", ".app-list-container", ".app-switcher",
        ".app-grid", "[data-page-route='apps'] .layout-main-section"
    ].join(", ");

    function visibleAppGrid(scope = document) {
        return [...scope.querySelectorAll(APP_GRID_SELECTOR)].find((element) =>
            element && element.getClientRects().length && element.querySelector("a, .app-icon, .desktop-icon, .app-card, img")
        ) || null;
    }

    function isDesktopRoute() {
        const current = route();
        const path = location.pathname.replace(/\/+$/, "") || "/";
        if (visibleAppGrid()) return true;
        if (!["/desk", "/app"].includes(path)) return false;
        return current.length === 0 || !current[0] || ["desktop", "apps"].includes(current[0]);
    }

    function desktopRoot() {
        const grid = visibleAppGrid();
        return grid?.closest(".page-container, #page-desktop, #page-apps, .desktop-page, .apps-page")
            || grid?.parentElement
            || document.querySelector("#page-desktop, #page-apps, .page-container[data-page-route='desktop'], .page-container[data-page-route='apps'], .desktop-page, .apps-page")
            || ((route().length === 0 || ["desktop", "apps"].includes(route()[0]))
                ? document.querySelector(".page-container:not(.hide) .layout-main-section, .layout-main-section")
                : null);
    }

    function appGrid(root) {
        if (!root) return null;
        const discovered = visibleAppGrid(root) || (root.matches?.(APP_GRID_SELECTOR) ? root : null);
        if (discovered) return discovered;
        const iconLinks = root.querySelectorAll("a[href^='/app/'], a[href^='#/app/'], .app-icon, .desktop-icon");
        return iconLinks.length >= 3 ? root : null;
    }

    async function configuration() {
        if (configPromise) return configPromise;
        configPromise = frappe.call({
            method: "qorg.qorg.experience.api.get_effective_experience",
            type: "GET",
        }).then((response) => response.message || {}).catch(() => ({}));
        return configPromise;
    }

    function greeting() {
        const hour = new Date().getHours();
        if (hour < 12) return __("Good morning");
        if (hour < 18) return __("Good afternoon");
        return __("Good evening");
    }

    function userName() {
        const fullName = frappe.boot?.user?.full_name || frappe.boot?.user_info?.[frappe.session.user]?.fullname;
        return fullName || frappe.session.user || "";
    }

    function companyName(config) {
        return config.company || frappe.defaults?.get_default?.("company") || "";
    }

    function renderHero(root, config) {
        let hero = root.querySelector(`#${HERO_ID}`);
        if (!hero) {
            hero = document.createElement("section");
            hero.id = HERO_ID;
            hero.className = "qorg-smart-desktop-hero";
            hero.setAttribute("aria-labelledby", "qorg-smart-desktop-title");
            const grid = appGrid(root);
            (grid?.parentElement || root.querySelector(".layout-main-section") || root).prepend(hero);
        }
        const modules = Array.isArray(config.modules) ? config.modules.length : 0;
        const profile = config.profile || __("Standard experience");
        const company = companyName(config);
        hero.innerHTML = `
            <div class="qorg-smart-desktop-hero__copy">
                <span class="qorg-smart-desktop-eyebrow">${escape(__("Your workspace"))}</span>
                <h1 id="qorg-smart-desktop-title">${escape(greeting())}, ${escape(userName())}</h1>
                <p>${escape(company || profile)}</p>
                <button type="button" class="qorg-smart-desktop-search" aria-label="${escape(__("Search"))}">
                    <span>${escape(__("Search applications, documents, and actions"))}</span><kbd>Ctrl K</kbd>
                </button>
            </div>
            <div class="qorg-smart-desktop-hero__meta" aria-label="${escape(__("Experience status"))}">
                <span><strong>${escape(profile)}</strong><small>${escape(__("Experience profile"))}</small></span>
                ${modules ? `<span><strong>${modules}</strong><small>${escape(__("Available areas"))}</small></span>` : ""}
                <button type="button" class="btn btn-primary qorg-smart-desktop-open">${escape(__("Open management workspace"))}</button>
            </div>`;
        hero.querySelector(".qorg-smart-desktop-open")?.addEventListener("click", () => frappe.set_route("workspace", "management-overview"));
        hero.querySelector(".qorg-smart-desktop-search")?.addEventListener("click", () => {
            const nativeSearch = document.querySelector(".search-bar input, [data-target='navbar-search'], .awesomebar input, input#navbar-search");
            if (nativeSearch) { nativeSearch.focus(); nativeSearch.click(); return; }
            document.dispatchEvent(new KeyboardEvent("keydown", {key: "k", code: "KeyK", ctrlKey: true, bubbles: true}));
        });
    }

    function decorateCards(root) {
        const grid = appGrid(root);
        if (!grid) return;
        grid.classList.add("qorg-smart-desktop-grid");
        const candidates = grid.querySelectorAll(":scope > a, :scope > div, .app-icon, .desktop-icon, .app-card");
        candidates.forEach((card) => {
            if (card.closest(`#${HERO_ID}`)) return;
            const target = card.matches("a, .app-card, .desktop-icon") ? card : card.closest("a, .app-card, .desktop-icon") || card;
            target.classList.add("qorg-smart-desktop-card");
            const label = target.querySelector(".app-title, .app-name, .desktop-icon-name, .title") || target.querySelector("span");
            if (label) label.classList.add("qorg-smart-desktop-card__title");
            const image = target.querySelector("img, .app-logo, .app-icon");
            if (image) image.classList.add("qorg-smart-desktop-card__icon");
        });
    }

    async function enhance() {
        scheduled = false;
        const root = desktopRoot();
        if (!isDesktopRoute() || !root || frappe.session?.user === "Guest") {
            document.documentElement.classList.remove(ROOT_CLASS);
            document.getElementById(HERO_ID)?.remove();
            return;
        }
        document.documentElement.classList.add(ROOT_CLASS);
        root.dataset.qorgSurface = "desktop";
        decorateCards(root);
        const config = await configuration();
        if (!isDesktopRoute() || !desktopRoot()) return;
        if (config.enabled !== false) renderHero(root, config);
        decorateCards(root);
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(enhance);
    }

    const onReady = (callback) => {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", callback, { once: true });
        } else {
            callback();
        }
    };
    onReady(schedule);
    frappe.after_ajax?.(schedule);
    frappe.router?.on?.("change", () => {
        configPromise = null;
        schedule();
    });
    new MutationObserver((mutations) => {
        if (!isDesktopRoute()) return;
        if (mutations.some((mutation) => [...mutation.addedNodes].some((node) => node.nodeType === 1 && (node.matches?.("#page-desktop, .desktop-page, .apps-container, .app-list, .desktop-icons") || node.querySelector?.("#page-desktop, .desktop-page, .apps-container, .app-list, .desktop-icons"))))) schedule();
    }).observe(document.documentElement, {childList: true, subtree: true});
})();
