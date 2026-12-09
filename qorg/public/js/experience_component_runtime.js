(() => {
    "use strict";

    const root = document.documentElement;
    let scheduled = false;

    const classify = (selector, className) => {
        document.querySelectorAll(selector).forEach((element) => element.classList.add(className));
    };

    function markRequiredFields() {
        document.querySelectorAll(".frappe-control[data-fieldname]").forEach((control) => {
            const required = control.querySelector(".reqd") || control.querySelector("[aria-required='true']");
            control.classList.toggle("experience-control-required", Boolean(required));
        });
    }

    function markEmptyStates() {
        document.querySelectorAll(".no-result, .msgprint, .list-loading, .report-loading-state").forEach((state) => {
            state.classList.add("experience-component-state");
        });
    }

    function enhance() {
        scheduled = false;
        if (root.dataset.qorgScope !== "desk") return;

        classify(".form-page, .form-layout", "experience-form-surface");
        classify(".list-view-container, .list-view", "experience-list-surface");
        classify(".report-view, .report-wrapper, .query-report", "experience-report-surface");
        classify(".modal-dialog", "experience-dialog-surface");
        classify(".form-dashboard, .form-dashboard-section", "experience-dashboard-surface");
        classify(".grid-field, .form-grid", "experience-grid-surface");
        classify(".form-tabs-list, .nav-tabs", "experience-tabs-surface");
        classify(".page-form", "experience-filter-surface");
        markRequiredFields();
        markEmptyStates();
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
    frappe.router?.on?.("change", schedule);
    $(document).on("form-refresh shown.bs.modal", schedule);

    new MutationObserver((mutations) => {
        if (mutations.some((mutation) => mutation.addedNodes.length)) schedule();
    }).observe(document.body || document.documentElement, {childList: true, subtree: true});
})();
