(() => {
    "use strict";
    const MEDIA = window.matchMedia("(max-width: 767px)");
    const ROOT_CLASS = "experience-mobile-actions";
    let scheduled = false;

    const visible = (el) => !!el && !el.disabled && el.getClientRects().length > 0 && getComputedStyle(el).visibility !== "hidden";
    const label = (el) => (el?.textContent || el?.getAttribute("aria-label") || el?.title || "").trim();
    const formRoot = () => window.cur_frm?.page?.wrapper?.get?.(0) || null;

    function candidates(root) {
        if (!root) return [];
        const selectors = [
            ".page-actions .btn-primary",
            ".standard-actions .btn-primary",
            ".custom-actions .btn-primary",
            ".page-actions .btn-default",
            ".standard-actions .btn-default",
            ".custom-actions .btn-default"
        ];
        const seen = new Set();
        return selectors.flatMap((selector) => [...root.querySelectorAll(selector)]).filter((button) => {
            if (!visible(button) || button.closest(`.${ROOT_CLASS}`) || seen.has(button)) return false;
            const text = label(button);
            if (!text || button.matches(".menu-btn-group, .icon-btn")) return false;
            seen.add(button);
            return true;
        });
    }

    function invoke(original) {
        if (!visible(original)) return;
        original.focus({preventScroll: true});
        original.click();
    }

    function openSecondary(actions) {
        const dialog = new frappe.ui.Dialog({title: __("More actions"), size: "small"});
        const list = document.createElement("div");
        list.className = "experience-mobile-actions__sheet";
        actions.forEach((action) => {
            const button = document.createElement("button");
            button.type = "button";
            button.className = "btn btn-default";
            button.textContent = label(action);
            button.addEventListener("click", () => { dialog.hide(); invoke(action); });
            list.appendChild(button);
        });
        dialog.$body.empty().append(list);
        dialog.show();
    }

    function remove() { document.querySelectorAll(`.${ROOT_CLASS}`).forEach((el) => el.remove()); }

    function render() {
        scheduled = false;
        remove();
        const frm = window.cur_frm;
        if (!MEDIA.matches || !frm || frm.is_new?.() && !frm.page) return;
        const root = formRoot();
        const actions = candidates(root);
        if (!actions.length) return;
        const primary = actions[0];
        const bar = document.createElement("div");
        bar.className = ROOT_CLASS;
        bar.dataset.document = `${frm.doctype}:${frm.doc?.name || "new"}`;
        bar.setAttribute("role", "group");
        bar.setAttribute("aria-label", __("Document actions"));
        const main = document.createElement("button");
        main.type = "button";
        main.className = "btn btn-primary experience-mobile-actions__primary";
        main.textContent = label(primary);
        main.addEventListener("click", () => invoke(primary));
        bar.appendChild(main);
        if (actions.length > 1) {
            const more = document.createElement("button");
            more.type = "button";
            more.className = "btn btn-default experience-mobile-actions__more";
            more.setAttribute("aria-label", __("More actions"));
            more.textContent = "⋯";
            more.addEventListener("click", () => openSecondary(actions.slice(1)));
            bar.appendChild(more);
        }
        document.body.appendChild(bar);
    }

    function schedule() {
        if (scheduled) return;
        scheduled = true;
        requestAnimationFrame(render);
    }

    MEDIA.addEventListener?.("change", schedule);
    $(document).on("form-refresh", schedule);
    frappe.after_ajax?.(schedule);
    frappe.router?.on?.("change", () => { remove(); schedule(); });
})();
