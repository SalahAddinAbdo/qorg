(() => {
    "use strict";
    const root = document.documentElement;
    let scheduled = false;

    function surface() {
        const path = location.pathname.replace(/\/+$/, "") || "/";
        if (["/login", "/signup", "/forgot", "/update-password"].some((item) => path === item || path.startsWith(`${item}/`))) return "authentication";
        if (path === "/printview" || path.startsWith("/printview/")) return "print";
        if (document.querySelector(".web-form-container, .web-form-wrapper")) return "web-form";
        if (document.querySelector(".qorg-supplier-nav, .qorg-people-nav, .qorg-page-shell")) return "portal";
        return "website";
    }

    function apply() {
        scheduled = false;
        if (root.dataset.qorgScope === "desk") return;
        const value = surface();
        root.dataset.experienceWebSurface = value;
        root.classList.toggle("experience-authentication", value === "authentication");
        root.classList.toggle("experience-portal", value === "portal" || value === "web-form");
        root.classList.toggle("experience-print", value === "print");
        document.querySelectorAll(".web-form-container, .web-form-wrapper").forEach((item) => item.classList.add("experience-web-form"));
        document.querySelectorAll("main .container, .page-content").forEach((item) => item.classList.add("experience-web-content"));
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(apply);
    }

    document.addEventListener("DOMContentLoaded", schedule, {once: true});
    window.addEventListener("pageshow", schedule, {passive: true});
    new MutationObserver((mutations) => {
        if (mutations.some((mutation) => mutation.addedNodes.length)) schedule();
    }).observe(document.documentElement, {childList: true, subtree: true});
    schedule();
})();
