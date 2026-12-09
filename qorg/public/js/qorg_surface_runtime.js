(() => {
    "use strict";

    const root = document.documentElement;
    const SURFACE_CLASSES = [
        "qorg-surface-desktop", "qorg-surface-workspace", "qorg-surface-list",
        "qorg-surface-form", "qorg-surface-report", "qorg-surface-page"
    ];
    let scheduled = false;

    function currentSurface() {
        const route = window.frappe?.get_route?.() || [];
        const first = String(route[0] || "").toLowerCase();
        if (!first || first === "desktop") return "desktop";
        if (first === "workspace") return "workspace";
        if (first === "list") return "list";
        if (first === "form") return "form";
        if (first.includes("report")) return "report";
        return "page";
    }

    function apply() {
        scheduled = false;
        const surface = currentSurface();
        root.classList.remove(...SURFACE_CLASSES);
        root.classList.add(`qorg-surface-${surface}`);
        root.dataset.qorgSurface = surface;
        root.dataset.qorgDirection = root.dir || document.body?.dir || "ltr";

        document.querySelectorAll(".page-container").forEach((page) => {
            page.dataset.qorgEnhanced = "true";
        });
        document.querySelectorAll(".modal-dialog").forEach((dialog) => {
            dialog.classList.add("qorg-component-dialog");
        });
        document.querySelectorAll(".list-row-container").forEach((row) => {
            row.classList.add("qorg-component-list-row");
        });
        document.querySelectorAll(".form-section, .section-body").forEach((section) => {
            section.classList.add("qorg-component-section");
        });
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(apply);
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
    frappe.router?.on?.("change", schedule);

    new MutationObserver((mutations) => {
        const relevant = mutations.some((mutation) => [...mutation.addedNodes].some((node) =>
            node.nodeType === 1 && (node.matches?.(".modal-dialog, .list-row-container, .form-section, .page-container") ||
            node.querySelector?.(".modal-dialog, .list-row-container, .form-section, .page-container"))
        ));
        if (relevant) schedule();
    }).observe(document.body || document.documentElement, {childList: true, subtree: true});
})();
