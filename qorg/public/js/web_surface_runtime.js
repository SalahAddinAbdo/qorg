(() => {
    "use strict";
    const root = document.documentElement;
    let scheduled = false;
    const formSelector = ".web-form-container, .web-list-container";

    function surface() {
        const path = location.pathname.replace(/\/+$/, "") || "/";
        if (["/login", "/signup", "/forgot", "/update-password"].some((item) => path === item || path.startsWith(`${item}/`))) return "authentication";
        if (path === "/printview" || path.startsWith("/printview/")) return "print";
        if (document.querySelector(formSelector)) return "web-form";
        if (document.querySelector(".qorg-portal, .qorg-page-shell, .qorg-list-page, .qorg-procurement-page")) return "portal";
        return "website";
    }

    function applyFormPresentation() {
        const config = window.frappe?.web_form_doc?.qorg_presentation;
        const hex = (value) => typeof value === "string" && /^#[0-9a-f]{6}$/i.test(value);
        document.querySelectorAll(formSelector).forEach((container) => {
            const enabled = config?.enhanced === true;
            container.classList.toggle("qorg-managed-presentation", enabled);
            container.classList.toggle("qorg-form-hero", enabled && config.hero === true);
            container.classList.toggle("qorg-form-sticky", enabled && config.sticky === true);
            container.classList.toggle("qorg-form-hide-child-name", enabled && config.hide_child_name === true);
            const width = Number(config?.width);
            if (enabled && Number.isInteger(width) && width >= 760 && width <= 1600) {
                container.style.setProperty("--qorg-web-content-width", `${width}px`);
            } else container.style.removeProperty("--qorg-web-content-width");
            for (const [property, value] of Object.entries({
                "--qorg-brand-primary": config?.primary,
                "--qorg-button-bg": config?.primary,
                "--qorg-button-text": config?.button_text,
                "--qorg-brand-secondary": config?.accent
            })) {
                if (enabled && hex(value)) container.style.setProperty(property, value);
                else container.style.removeProperty(property);
            }
            const notice = container.querySelector(".qorg-form-privacy-notice");
            const intro = container.querySelector(".web-form-header .web-form-introduction");
            // Preserve the native header and do not display a privacy notice
            // on view/list routes. Text is never interpolated as HTML.
            if (enabled && intro && config.privacy_notice) {
                if (!notice) {
                    const element = document.createElement("p");
                    element.className = "qorg-form-privacy-notice";
                    element.textContent = config.privacy_notice;
                    intro.after(element);
                } else if (notice.textContent !== config.privacy_notice) {
                    notice.textContent = config.privacy_notice;
                }
            } else notice?.remove();
        });
    }

    function apply() {
        scheduled = false;
        if (root.dataset.qorgScope === "desk") return;
        const value = surface();
        root.dataset.experienceWebSurface = value;
        root.classList.toggle("experience-authentication", value === "authentication");
        root.classList.toggle("experience-portal", value === "portal" || value === "web-form");
        root.classList.toggle("experience-print", value === "print");
        if (value === "web-form") applyFormPresentation();
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(apply);
    }

    document.addEventListener("DOMContentLoaded", schedule, {once: true});
    window.addEventListener("load", schedule, {once: true});
    window.addEventListener("pageshow", schedule, {passive: true});
    new MutationObserver((mutations) => {
        if (mutations.some((mutation) => mutation.addedNodes.length)) schedule();
    }).observe(root, {childList: true, subtree: true});
    schedule();
})();
