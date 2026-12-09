(() => {
    "use strict";
    const root = document.documentElement;
    const QUERY = window.matchMedia("(max-width: 767px)");
    let scheduled = false;

    function viewportClass() {
        const width = window.innerWidth;
        return width <= 419 ? "compact" : width <= 767 ? "mobile" : width <= 1024 ? "tablet" : "desktop";
    }

    function apply() {
        scheduled = false;
        const mode = viewportClass();
        root.dataset.experienceViewport = mode;
        root.classList.toggle("experience-mobile", mode === "compact" || mode === "mobile");
        root.classList.toggle("experience-tablet", mode === "tablet");
        document.body?.style.setProperty("--experience-viewport-height", `${window.visualViewport?.height || window.innerHeight}px`);

        document.querySelectorAll(".modal-dialog").forEach((dialog) => {
            dialog.classList.toggle("experience-mobile-dialog", QUERY.matches);
        });
        document.querySelectorAll(".qorg-home-mobile-nav").forEach((nav) => {
            nav.setAttribute("role", "navigation");
            nav.setAttribute("aria-label", __("Primary navigation"));
        });
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(apply);
    }

    QUERY.addEventListener?.("change", schedule);
    window.visualViewport?.addEventListener("resize", schedule, {passive: true});
    window.addEventListener("orientationchange", schedule, {passive: true});
    const onReady = (callback) => {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", callback, { once: true });
        } else {
            callback();
        }
    };
    onReady(schedule);
    frappe.after_ajax?.(schedule);
    frappe.router?.on?.("change", schedule);
})();
