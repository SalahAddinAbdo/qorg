(() => {
    "use strict";
    const CLASS = "experience-journey";
    let generation = 0;
    const esc = (value) => frappe.utils.escape_html(String(value ?? ""));
    const labels = {planned: __("Planned"), ready: __("Ready"), active: __("In Progress"), partial: __("Partially Completed"), completed: __("Completed"), returned: __("Returned"), reopened: __("Reopened"), blocked: __("Blocked"), cancelled: __("Cancelled"), skipped: __("Skipped"), not_applicable: __("Not Applicable")};

    function mount(frm) {
        const wrapper = frm.page?.wrapper?.get?.(0);
        if (!wrapper) return null;
        const formLayout = wrapper.querySelector(".form-layout");
        if (formLayout?.parentElement) return formLayout.parentElement;
        return wrapper.querySelector(".form-page, .layout-main-section, .page-content") || wrapper;
    }

    function stageMarkup(stage, journey) {
        return `<span role="listitem" data-stage-key="${esc(stage.key)}" data-state="${esc(stage.state)}" aria-current="${stage.key === journey.current_stage ? "step" : "false"}"><i></i><b>${esc(__(stage.label))}</b>${stage.count ? `<small>${Number(stage.count)}</small>` : ""}<em>${esc(labels[stage.state] || __(stage.state))}</em>${stage.state_reason ? `<small class="experience-journey__reason">${esc(__(stage.state_reason))}</small>` : ""}${(stage.evidence || []).length ? `<div class="experience-journey__evidence">${stage.evidence.slice(0, 3).map((item) => `<a href="${esc(frappe.utils.get_form_link(item.doctype, item.name))}" title="${esc(item.doctype)}">${esc(item.name)}</a>`).join("")}${stage.evidence.length > 3 ? `<span>+${stage.evidence.length - 3}</span>` : ""}</div>` : ""}</span>`;
    }

    function graphMarkup(journey) {
        const graph = journey.graph || {};
        if (!graph.is_branched) return `<div class="experience-journey__rail" role="list" aria-label="${esc(__("Journey stages"))}">${journey.stages.map((stage) => stageMarkup(stage, journey)).join("")}</div>`;
        const byKey = Object.fromEntries(journey.stages.map((stage) => [stage.key, stage]));
        const edges = graph.edges || [];
        return `<div class="experience-journey__graph" role="group" aria-label="${esc(__("Journey branches and parallel routes"))}">
            ${(graph.lanes || []).map((lane) => `<section class="experience-journey__lane" data-lane="${esc(lane.key)}"><header><strong>${esc(__(lane.label))}</strong><small>${Number((lane.stages || []).length)} ${esc(__("stages"))}</small></header><div class="experience-journey__lane-rail" role="list">${(lane.stages || []).map((key) => byKey[key] ? stageMarkup(byKey[key], journey) : "").join("")}</div></section>`).join("")}
            ${edges.some((edge) => ["Return", "Reopen"].includes(edge.transition_type)) ? `<div class="experience-journey__corrective"><strong>${esc(__("Corrective paths"))}</strong>${edges.filter((edge) => ["Return", "Reopen"].includes(edge.transition_type)).map((edge) => `<span>${esc(__(edge.transition_type))}: ${esc(byKey[edge.from_stage]?.label || edge.from_stage)} → ${esc(byKey[edge.to_stage]?.label || edge.to_stage)}</span>`).join("")}</div>` : ""}
        </div>`;
    }

    function render(host, payload, selectedKey) {
        const journeys = payload.journeys || [];
        const journey = journeys.find((item) => item.key === selectedKey) || journeys[0];
        if (!journey) { host.remove(); return; }
        const counts = journey.stages.reduce((result, stage) => { result[stage.state] = (result[stage.state] || 0) + 1; return result; }, {});
        host.innerHTML = `
            <div class="experience-journey__heading">
                <div><span>${esc(__("Document journey"))}</span><strong>${esc(__(journey.label))}</strong><small>${esc(__(journey.mode))}</small>${journey.relationship_status && journey.relationship_status.startsWith("Unconfirmed") ? `<small class="experience-journey__unconfirmed">${esc(__("Potential journey only. No confirmed related documents were found."))}</small>` : ""}${journey.route ? `<div class="experience-journey__route"><b>${esc(__("Selected monitoring route"))}: ${esc(__(journey.route.route_label))}</b><small>${esc(__(journey.route.reason))}</small><em>${esc(__("Guidance only — navigation remains available"))}</em></div>` : ""}</div>
                ${journeys.length > 1 ? `<select class="form-control experience-journey__select" aria-label="${esc(__("Document journey"))}">${journeys.map((item) => `<option value="${esc(item.key)}" ${item.key === journey.key ? "selected" : ""}>${esc(__(item.label))}</option>`).join("")}</select>` : ""}
            </div>
            <div class="experience-journey__progress" aria-label="${esc(__("Journey progress"))}"><div><strong>${Number(journey.progress_percent || 0)}%</strong><span>${esc(__("completed"))}</span></div><small>${esc(__("Current position"))}: ${esc(__(journey.current_stage_label || ""))} · ${Number(journey.current_position || 0)} / ${Number(journey.total_stages || 0)}</small><progress max="100" value="${Number(journey.progress_percent || 0)}"></progress></div>
            <div class="experience-journey__summary">
                ${["active", "partial", "completed", "ready", "planned", "returned", "blocked"].filter((key) => Number(counts[key] || 0) > 0).map((key) => `<span><strong>${Number(counts[key] || 0)}</strong><small>${esc(labels[key])}</small></span>`).join("")}
            </div>
${graphMarkup(journey)}`;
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
