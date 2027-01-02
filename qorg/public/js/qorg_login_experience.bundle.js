(() => {
    "use strict";

    const root = document.documentElement;
    if (!["/", "/login", "/update-password", "/forgot", "/set-password"].includes(location.pathname)) return;
    const authSelector = ".for-login, .for-forgot, .for-signup, .for-email-login, .for-login-with-email-link, .for-reset-password";
    const login = document.querySelector(".for-login, .login-content");
    if (!login || root.dataset.qorgLoginMounted === "1") { delete root.dataset.qorgLoginPending; return; }

    const cacheKey = "qorg-login-experience-v1.3";
    const visitKey = "qorg-login-visited-v1";
    const fallback = {
        enable_login_experience: 1,
        login_image_panel_width: 48,
        login_slide_interval: 6,
        slides: [],
    };

    function safeJSON(value, fallbackValue) {
        try { return JSON.parse(value); } catch (_) { return fallbackValue; }
    }

    // Keep source strings in Frappe's standard __() form so translation extraction can discover them.
    const __ = (message, replacements = []) => {
        if (window.frappe?.__) return window.frappe.__(message, replacements);
        if (typeof window.__ === "function") return window.__(message, replacements);
        return replacements.reduce((text, value, index) => text.replace(`{${index}}`, value), message);
    };

    function isReturningVisitor() {
        try { return localStorage.getItem(visitKey) === "1"; } catch (_) { return false; }
    }

    function rememberVisit() {
        try { localStorage.setItem(visitKey, "1"); } catch (_) { /* storage may be unavailable */ }
    }

    const returningVisitor = isReturningVisitor();

    function applyTokens(tokens = {}) {
        if (window.qorgUIConfiguration?.apply) {
            window.qorgUIConfiguration.apply(tokens);
            return;
        }
        const values = {
            "--primary-color": tokens.primary_color,
            "--brand-color": tokens.primary_color,
            "--qorg-secondary-color": tokens.secondary_color,
            // Compatibility aliases for Frappe components that still read the
            // framework-wide variables. The modern visible Q Org fields remain
            // the only runtime source of truth; hidden legacy values are ignored.
            "--bg-color": "var(--qorg-page-bg)",
            "--fg-color": "var(--qorg-surface-bg)",
            "--card-bg": "var(--qorg-surface-bg)",
            "--control-bg": "var(--qorg-control-bg)",
            "--text-color": "var(--qorg-text)",
            "--text-muted": "var(--qorg-muted-text)",
            "--border-color": "var(--qorg-border)",
            "--light-border-color": "var(--qorg-border)",
            "--border-radius": "var(--qorg-default-field-radius)",
            "--border-radius-lg": "var(--qorg-default-card-radius)",
            "--card-border-radius": "var(--qorg-default-card-radius)",
            "--font-size-xs": tokens.font_size_xs ? `${tokens.font_size_xs}px` : null,
            "--font-size-sm": tokens.font_size_sm ? `${tokens.font_size_sm}px` : null,
            "--font-size-base": tokens.font_size_base ? `${tokens.font_size_base}px` : null,
            "--font-size-lg": tokens.font_size_lg ? `${tokens.font_size_lg}px` : null,
            "--qorg-font-size-h5": tokens.font_size_h5 ? `${tokens.font_size_h5}px` : null,
            "--qorg-font-size-h6": tokens.font_size_h6 ? `${tokens.font_size_h6}px` : null,
            "--font-size-xl": tokens.font_size_h4 ? `${tokens.font_size_h4}px` : null,
            "--font-size-2xl": tokens.font_size_h3 ? `${tokens.font_size_h3}px` : null,
            "--font-size-3xl": tokens.font_size_h2 ? `${tokens.font_size_h2}px` : null,
            "--font-size-4xl": tokens.font_size_h1 ? `${tokens.font_size_h1}px` : null,
            "--font-size-6xl": tokens.font_size_display ? `${tokens.font_size_display}px` : null,
            "--qorg-body-line-height": tokens.body_line_height,
            "--qorg-paragraph-line-height": tokens.paragraph_line_height,
            "--qorg-heading-line-height": tokens.heading_line_height,
            "--qorg-font-family": tokens.font_family,
            "--font-stack": tokens.font_family,
            "--qorg-font-weight-regular": tokens.font_weights?.[0],
            "--qorg-font-weight-medium": tokens.font_weights?.[Math.min(1, (tokens.font_weights?.length || 1) - 1)],
            "--qorg-font-weight-semibold": tokens.font_weights?.[Math.min(2, (tokens.font_weights?.length || 1) - 1)],
            "--qorg-font-weight-bold": tokens.font_weights?.[(tokens.font_weights?.length || 1) - 1],
        };
        Object.entries(values).forEach(([name, value]) => {
            if (value !== undefined && value !== null && value !== "") root.style.setProperty(name, value);
        });
        if (Object.prototype.hasOwnProperty.call(tokens, "font_family") && !tokens.font_family) {
            root.style.removeProperty("--qorg-font-family");
            root.style.removeProperty("--font-stack");
        }
    }

    function element(tag, className, text) {
        const node = document.createElement(tag);
        if (className) node.className = className;
        if (text) node.textContent = text;
        return node;
    }

    const originalParent = login.parentNode;
    const originalNextSibling = login.nextSibling;
    // Remember every native section, not just the first login card. The
    // compatibility adapter may move all of them before fresh settings arrive.
    const originalSections = [...new Set([login, ...document.querySelectorAll(authSelector)])]
        .map(node => ({node, parent: node.parentNode, next: node.nextSibling,
            attributes: Object.fromEntries(["style", "hidden", "aria-hidden", "dir"]
                .map(name => [name, node.getAttribute(name)]))}));
    const shell = element("main", "qorg-login-shell");
    const visual = element("section", "qorg-login-visual");
    visual.setAttribute("aria-label", "Organization information");
    const visualHeader = element("div", "qorg-login-visual__header");
    const brand = element("div", "qorg-login-brand");
    // The language control occupies the former return-link position.
    // Keep the legacy node detached for backward-compatible render logic.
    const returnLink = element("a", "qorg-login-return", "");
    returnLink.hidden = true;
    visualHeader.append(brand);
    const slidesHost = element("div", "qorg-login-slides");
    const dots = element("div", "qorg-login-dots");
    dots.setAttribute("role", "tablist");
    visual.append(visualHeader, slidesHost, dots);

    const formPanel = element("section", "qorg-login-form-panel");
    const utility = element("div", "qorg-login-utility");
    const formHost = element("div", "qorg-login-form-host");
    shell.style.setProperty("--qorg-login-media-width", "48%");
    shell.append(visual, formPanel);
    visualHeader.append(utility);
    formPanel.append(formHost);
    function mountExperience() {
        if (shell.isConnected) return;
        originalParent.insertBefore(shell, login.parentNode === originalParent ? login :
            (originalNextSibling?.parentNode === originalParent ? originalNextSibling : null));
        formHost.append(login);
        root.dataset.qorgLoginMounted = "1";
    }


    let timer = null;
    let activeIndex = 0;
    let slideNodes = [];

    function setActive(index, focus = false) {
        if (!slideNodes.length) return;
        activeIndex = (index + slideNodes.length) % slideNodes.length;
        slideNodes.forEach((slide, i) => {
            const active = i === activeIndex;
            slide.classList.toggle("is-active", active);
            slide.setAttribute("aria-hidden", active ? "false" : "true");
        });
        dots.querySelectorAll("button").forEach((button, i) => {
            button.classList.toggle("is-active", i === activeIndex);
            button.setAttribute("aria-selected", i === activeIndex ? "true" : "false");
            if (focus && i === activeIndex) button.focus();
        });
    }

    function startTimer(seconds) {
        clearInterval(timer);
        if (slideNodes.length < 2 || matchMedia("(prefers-reduced-motion: reduce)").matches) return;
        timer = setInterval(() => setActive(activeIndex + 1), Math.max(3, Math.min(30, +seconds || 6)) * 1000);
    }

    function renderSlides(slides = [], seconds = 6) {
        slidesHost.replaceChildren();
        dots.replaceChildren();
        slideNodes = [];
        const items = slides.slice(0, 6);
        visual.classList.toggle("has-no-image", !items.length);
        items.forEach((item, index) => {
            const slide = element("article", "qorg-login-slide");
            slide.style.setProperty("--qorg-slide-image", `url(${JSON.stringify(String(item.image || ""))})`);
            if (item.mobile_image) slide.style.setProperty("--qorg-slide-mobile-image", `url(${JSON.stringify(String(item.mobile_image))})`);
            slide.style.setProperty("--qorg-slide-position", String(item.image_position || "Center").toLowerCase());
            slide.style.setProperty("--qorg-slide-overlay", String(Math.max(0, Math.min(100, item.overlay_opacity == null ? 38 : Number(item.overlay_opacity))) / 100));
            const copy = element("div", `qorg-login-slide__copy align-${String(item.text_alignment || "Center").toLowerCase()}`);
            if (item.title) {
                const greeting = returningVisitor
                    ? __("Welcome back to {0}", [item.title])
                    : __("Welcome to {0}", [item.title]);
                copy.append(element("h2", "qorg-login-slide__title", `${returningVisitor ? "👋" : "✨"} ${greeting}`));
            }
            if (item.subtitle) copy.append(element("p", "qorg-login-slide__subtitle", item.subtitle));
            slide.append(copy);
            if (index > 0) slide.setAttribute("aria-hidden", "true");
            slidesHost.append(slide);
            slideNodes.push(slide);

            const dot = element("button", "qorg-login-dot");
            dot.type = "button";
            dot.setAttribute("role", "tab");
            dot.setAttribute("aria-label", `Slide ${index + 1}`);
            dot.addEventListener("click", () => { setActive(index, true); startTimer(seconds); });
            dots.append(dot);
        });
        setActive(0);
        startTimer(seconds);
    }

    function loadFont(url) {
        // Share the global runtime's stylesheet marker. Replace stale font
        // styles instead of accumulating a second login-specific stylesheet.
        const old = document.querySelector("link[data-qorg-ui-font]");
        if (!url) { old?.remove(); return; }
        if (old?.href === url) return;
        old?.remove();
        const link = document.createElement("link");
        link.rel = "stylesheet";
        link.href = url;
        link.dataset.qorgUiFont = "1";
        document.head.append(link);
    }

    document.addEventListener("click", () => {
        const options = utility.querySelector(".qorg-language-options");
        const trigger = utility.querySelector(".qorg-language-trigger");
        if (options) options.hidden = true;
        if (trigger) trigger.setAttribute("aria-expanded", "false");
    });

    function renderLanguage(config) {
        utility.querySelector(".qorg-language-menu")?.remove();
        if (!config.show_login_language_switcher || !config.languages?.length) return;
        const menu = element("div", "qorg-language-menu");
        const trigger = element("button", "qorg-language-trigger");
        trigger.type = "button";
        trigger.setAttribute("aria-expanded", "false");
        const current = config.languages.find((item) => item.language_code === config.current_language) || config.languages[0];
        trigger.append(element("span", "qorg-language-icon", "◎"), element("span", "qorg-language-name", current.language_name), element("span", "qorg-language-chevron", "⌄"));
        const options = element("div", "qorg-language-options");
        options.hidden = true;
        config.languages.forEach((item) => {
            const button = element("button", "qorg-language-option", item.language_name);
            button.type = "button";
            button.dataset.language = item.language_code;
            button.addEventListener("click", async () => {
                await frappe.call({method: "qorg.qorg.design_system.api.set_login_language", args: {language: item.language_code}});
                location.reload();
            });
            options.append(button);
        });
        trigger.addEventListener("click", (event) => {
            event.stopPropagation();
            options.hidden = !options.hidden;
            trigger.setAttribute("aria-expanded", options.hidden ? "false" : "true");
        });
        menu.append(trigger, options);
        utility.append(menu);
    }

    function disableExperience() {
        clearInterval(timer);
        if (shell.isConnected) {
            for (const {node, parent, next, attributes} of [...originalSections].reverse()) {
                if (shell.contains(node)) parent.insertBefore(node, next?.parentNode === parent ? next : null);
                for (const [name, value] of Object.entries(attributes)) {
                    if (value === null) node.removeAttribute(name);
                    else node.setAttribute(name, value);
                }
            }
            shell.remove();
        }
        delete root.dataset.qorgLoginExperience;
        delete root.dataset.qorgLoginMounted;
        delete root.dataset.qorgLoginReady;
        delete root.dataset.qorgLoginPending;
    }

    function render(config) {
        if (!config) return;
        if (config.enable_login_experience === 0 || config.enable_login_experience === "0" || config.enable_login_experience === false) {
            disableExperience();
            return;
        }
        mountExperience();
        applyTokens({...config.ui_tokens, font_stylesheet_url: config.font_stylesheet_url, local_font_faces: config.local_font_faces});
        if (!window.qorgUIConfiguration?.apply) loadFont(config.font_stylesheet_url);
        shell.style.setProperty("--qorg-login-media-width", `${Math.max(35, Math.min(60, +config.login_image_panel_width || 48))}%`);
        rememberVisit();
        brand.replaceChildren();
        if (config.login_brand_logo) {
            const image = document.createElement("img");
            image.src = config.login_brand_logo;
            image.alt = "";
            brand.append(image);
        }
        renderSlides(config.slides || [], config.login_slide_interval);
        renderLanguage(config);
        formPanel.querySelector(".qorg-login-footer")?.remove();
        if (config.login_footer_text) formPanel.append(element("footer", "qorg-login-footer", config.login_footer_text));
        root.dataset.qorgLoginExperience = "1";
    }

    const bootstrap = document.getElementById("qorg-login-bootstrap");
    const initial = bootstrap && safeJSON(bootstrap.textContent, null);
    if (initial) {
        // Fresh server settings are authoritative, including disabled mode.
        // Do not briefly render an obsolete localStorage configuration or
        // make a second network request before showing the native form.
        try {
            localStorage.setItem(cacheKey, JSON.stringify(initial));
        } catch (_) { /* storage is optional */ }
        try { render(initial); }
        catch (_) { disableExperience(); }
        return;
    }
    let cached = null;
    try { cached = safeJSON(localStorage.getItem(cacheKey), null); } catch (_) { /* native storage is optional */ }
    // Support older pages that do not provide a server bootstrap.
    render(cached || fallback);
    fetch("/api/method/qorg.qorg.design_system.api.get_login_experience", {
        credentials: "same-origin", cache: "no-store", headers: {Accept:"application/json"}
    }).then(response => {
        if (!response.ok) throw new Error("Login presentation HTTP " + response.status);
        return response.json();
    }).then((response) => {
        const config = response.message || fallback;
        try { localStorage.setItem(cacheKey, JSON.stringify(config)); } catch (_) { /* apply fresh settings anyway */ }
        render(config);
    }).catch(() => render(cached || fallback));
})();


/* v4.0 consolidated authentication compatibility runtime */
(() => {
    "use strict";

    const AUTH_SELECTOR = ".for-login, .for-forgot, .for-signup, .for-email-login, .for-login-with-email-link, .for-reset-password";
    const HASHES = new Set(["#login", "#forgot", "#signup", "#login-with-email-link", "#reset-password"]);
    const AUTH_PATHS = new Set(["/", "/login", "/update-password", "/forgot", "/set-password"]);
    let repairQueued = false;
    let observer = null;


    const HASH_SECTION = {
        "#login": ".for-login",
        "#forgot": ".for-forgot",
        "#signup": ".for-signup",
        "#login-with-email-link": ".for-login-with-email-link, .for-email-login",
        "#reset-password": ".for-reset-password",
    };

    function activeAuthenticationSelector() {
        if (location.pathname === "/update-password" || location.pathname === "/set-password") {
            return ".for-reset-password";
        }
        return HASH_SECTION[location.hash] || ".for-login";
    }

    function revealActiveAuthenticationSection(loginShell) {
        const host = formHost(loginShell);
        if (!host) return false;
        const selector = activeAuthenticationSelector();
        let active = host.querySelector(selector);
        if (!active && selector !== ".for-login") active = host.querySelector(".for-login");
        host.querySelectorAll(AUTH_SELECTOR).forEach((section) => {
            const show = section === active;
            section.hidden = !show;
            section.setAttribute("aria-hidden", show ? "false" : "true");
            section.style.setProperty("display", show ? "block" : "none", "important");
            section.style.setProperty("visibility", show ? "visible" : "hidden", "important");
            section.style.setProperty("opacity", show ? "1" : "0", "important");
        });
        const panel = loginShell.querySelector(".qorg-login-form-panel");
        if (panel) {
            panel.hidden = false;
            panel.style.setProperty("display", "flex", "important");
            panel.style.setProperty("visibility", "visible", "important");
            panel.style.setProperty("opacity", "1", "important");
        }
        host.hidden = false;
        host.style.setProperty("display", "block", "important");
        host.style.setProperty("visibility", "visible", "important");
        host.style.setProperty("opacity", "1", "important");
        return !!active;
    }

    function direction() {
        const html = document.documentElement;
        const declared = html.getAttribute("dir") || document.body?.getAttribute("dir");
        if (declared === "rtl" || declared === "ltr") return declared;
        const language = (html.lang || document.body?.lang || "").toLowerCase();
        return /^(ar|fa|he|ur)(-|$)/.test(language) ? "rtl" : "ltr";
    }

    function shell() {
        return document.querySelector(".qorg-login-shell");
    }

    function formHost(loginShell) {
        return loginShell?.querySelector(".qorg-login-form-host") || loginShell?.querySelector(".qorg-login-form-panel");
    }

    function applyDirection(loginShell) {
        const value = direction();
        loginShell.dataset.qorgDirection = value;
        loginShell.setAttribute("dir", "ltr");
        loginShell.querySelector(".qorg-login-form-panel")?.setAttribute("dir", value);
        loginShell.querySelector(".qorg-login-visual")?.setAttribute("dir", value);
    }

    function safeAppend(host, section) {
        if (!host || !section || host === section) return false;
        if (section.contains(host)) return false;
        if (section.parentElement === host) return false;
        host.appendChild(section);
        return true;
    }

    function moveAuthenticationSections(loginShell) {
        const host = formHost(loginShell);
        if (!host) return;
        document.querySelectorAll(AUTH_SELECTOR).forEach((section) => {
            safeAppend(host, section);
            section.setAttribute("dir", loginShell.dataset.qorgDirection || direction());
        });
    }

    function normalizeLinks(root = document) {
        root.querySelectorAll('a[href^="#"]').forEach((link) => {
            const hash = new URL(link.href, location.href).hash;
            if (!HASHES.has(hash)) return;
            link.removeAttribute("target");
            link.removeAttribute("rel");
        });
    }

    function repair() {
        repairQueued = false;
        if (!AUTH_PATHS.has(location.pathname)) return true;
        const loginShell = shell();
        if (!loginShell) return false;
        applyDirection(loginShell);
        moveAuthenticationSections(loginShell);
        revealActiveAuthenticationSection(loginShell);
        normalizeLinks(loginShell);
        document.documentElement.dataset.qorgLoginReady = "1";
        delete document.documentElement.dataset.qorgLoginPending;
        return true;
    }

    function scheduleRepair() {
        if (repairQueued) return;
        repairQueued = true;
        requestAnimationFrame(() => {
            repair();
            // Frappe also changes authentication visibility during hash routing.
            // Re-apply once after its synchronous/hash handlers complete.
            window.setTimeout(repair, 40);
        });
    }

    document.addEventListener("click", (event) => {
        const link = event.target.closest('a[href^="#"]');
        if (!link || !AUTH_PATHS.has(location.pathname) || !shell()) return;
        const hash = new URL(link.href, location.href).hash;
        if (!HASHES.has(hash)) return;
        event.preventDefault();
        link.removeAttribute("target");
        if (location.hash === hash) dispatchEvent(new HashChangeEvent("hashchange"));
        else location.hash = hash;
        scheduleRepair();
    }, true);

    addEventListener("hashchange", scheduleRepair);
    addEventListener("pageshow", scheduleRepair);
    document.addEventListener("DOMContentLoaded", scheduleRepair, {once: true});

    if (AUTH_PATHS.has(location.pathname)) {
        repair();
        observer = new MutationObserver(scheduleRepair);
        observer.observe(document.documentElement, {childList: true, subtree: true});
        let attempts = 0;
        const timer = setInterval(() => {
            attempts += 1;
            const done = repair();
            if (done || attempts >= 40) {
                clearInterval(timer);
                if (done && observer) {
                    setTimeout(() => observer.disconnect(), 1000);
                }
            }
        }, 25);
    }
})();

