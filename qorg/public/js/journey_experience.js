(() => {
    "use strict";
    const CLASS = "experience-journey";
    let generation = 0;
    const esc = (value) => frappe.utils.escape_html(String(value ?? ""));
    const labels = {completed: __("Completed"), active: __("Active"), blocked: __("Blocked"), partial: __("Partial"), returned: __("Returned"), available: __("Available")};

    function mount(frm) {
        const wrapper = frm.page?.wrapper?.get?.(0);
        if (!wrapper) return null;
        const formLayout = wrapper.querySelector(".form-layout");
        if (formLayout?.parentElement) return formLayout.parentElement;
        return wrapper.querySelector(".form-page, .layout-main-section, .page-content") || wrapper;
    }

    function render(host, payload, selectedKey) {
        const journeys = payload.journeys || [];
        const journey = journeys.find((item) => item.key === selectedKey) || journeys[0];
        if (!journey) { host.remove(); return; }
        const counts = journey.stages.reduce((result, stage) => { result[stage.state] = (result[stage.state] || 0) + 1; return result; }, {});
        host.innerHTML = `
            <div class="experience-journey__heading">
                <div><span>${esc(__("Document journey"))}</span><strong>${esc(__(journey.label))}</strong><small>${esc(__(journey.mode))}</small></div>
                ${journeys.length > 1 ? `<select class="form-control experience-journey__select" aria-label="${esc(__("Document journey"))}">${journeys.map((item) => `<option value="${esc(item.key)}" ${item.key === journey.key ? "selected" : ""}>${esc(__(item.label))}</option>`).join("")}</select>` : ""}
            </div>
            <div class="experience-journey__summary">
                ${["active", "partial", "completed", "returned", "blocked", "available"].map((key) => `<span><strong>${Number(counts[key] || 0)}</strong><small>${esc(labels[key])}</small></span>`).join("")}
            </div>
            <div class="experience-journey__rail" role="list" aria-label="${esc(__("Journey stages"))}">
                ${journey.stages.map((stage) => `<span role="listitem" data-state="${esc(stage.state)}" aria-current="${stage.key === journey.current_stage ? "step" : "false"}"><i></i><b>${esc(__(stage.label))}</b>${stage.count ? `<small>${Number(stage.count)}</small>` : ""}<em>${esc(labels[stage.state] || __(stage.state))}</em></span>`).join("")}
            </div>`;
        host.querySelector("select")?.addEventListener("change", (event) => render(host, payload, event.target.value));
    }

    async function refresh() {
        const token = ++generation;
        const frm = window.cur_frm;
        document.querySelectorAll(`.${CLASS}`).forEach((element) => { if (!frm || element.dataset.document !== `${frm.doctype}:${frm.doc?.name}`) element.remove(); });
        if (!frm || frm.is_new() || !frm.doc?.name) return;
        const point = mount(frm); if (!point) return;
        let host = point.querySelector(`:scope > .${CLASS}`);
        if (!host) {
            host = document.createElement("section");
            host.className = CLASS;
            host.dataset.document = `${frm.doctype}:${frm.doc.name}`;
            host.setAttribute("aria-label", __("Document journey"));
            const anchor = point.querySelector(":scope > .form-layout, :scope > .form-page, :scope > .form-dashboard");
            if (anchor && anchor.parentNode === point) point.insertBefore(host, anchor);
            else point.prepend(host);
        }
        host.innerHTML = `<div class="experience-journey__error">${esc(__("Loading document journey"))}</div>`;
        try {
            const response = await frappe.call({method: "qorg.qorg.experience.generic_journeys.get_document_journeys", args: {doctype: frm.doctype, name: frm.doc.name}});
            if (token !== generation || frm.doc.name !== window.cur_frm?.doc?.name) return;
            const payload = response.message || {};
            if (!(payload.journeys || []).length) { host.remove(); return; }
            render(host, payload);
        } catch (error) {
            if (token === generation) host.remove();
        }
    }

    $(document).on("form-refresh", refresh);
    frappe.router?.on?.("change", () => { generation += 1; refresh(); });
})();
