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
        const evidence = (stage.evidence || []).slice(0, 3);
        const ids = evidence.map((item) => `<a href="${esc(frappe.utils.get_form_link(item.doctype, item.name))}" title="${esc(item.doctype)}">${esc(item.name)}</a>`).join("");
        return `<span role="listitem" class="experience-journey__stage" data-stage-key="${esc(stage.key)}" data-state="${esc(stage.state)}" aria-current="${stage.key === journey.current_stage ? "step" : "false"}" title="${esc(__(stage.state_reason || ""))}">
            <i aria-hidden="true"></i><b>${esc(__(stage.label))}</b><em>${esc(labels[stage.state] || __(stage.state))}</em>
            ${ids ? `<div class="experience-journey__evidence">${ids}</div>` : ""}
        </span>`;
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
        const ordered = [...journeys].sort((a, b) => (a.applicability_status === "applicable" ? 0 : 1) - (b.applicability_status === "applicable" ? 0 : 1));
        const journey = ordered.find((item) => item.key === selectedKey) || ordered[0];
        if (!journey) { host.remove(); return; }
        const counts = journey.stages.reduce((result, stage) => { result[stage.state] = (result[stage.state] || 0) + 1; return result; }, {});
        const completed = Number(journey.completed_stages || 0);
        const total = Number(journey.total_stages || journey.stages.length);
        const percent = Math.max(0, Math.min(100, Number(journey.progress_percent || 0)));
        const choices = ordered.filter((item) => item.applicability_status !== "not_applicable");
        host.innerHTML = `
            <div class="experience-journey__compact-head">
                <div class="experience-journey__compact-title"><strong>${esc(__(journey.label))}</strong>
                    <small>${esc(__("Current"))}: ${esc(__(journey.current_stage_label || ""))} · ${completed}/${total} ${esc(__("completed"))}</small>
                </div>
                ${choices.length > 1 ? `<select class="form-control experience-journey__select" aria-label="${esc(__("Document journey"))}">${choices.map((item) => `<option value="${esc(item.key)}" ${item.key === journey.key ? "selected" : ""}>${esc(__(item.label))}${item.applicability_status === "candidate" ? " (" + esc(__("Potential")) + ")" : ""}</option>`).join("")}</select>` : ""}
                <span class="experience-journey__compact-percent">${percent}%</span>
            </div>
            <progress class="experience-journey__compact-progress" max="100" value="${percent}" aria-label="${esc(__("Journey progress"))}"></progress>
            ${journey.applicability_status === "candidate" && choices.length > 1 ? `<small class="experience-journey__unconfirmed">${esc(__("Potential route: applicability is not yet confirmed"))}</small>` : ""}
            ${journey.relationship_status?.startsWith("Unconfirmed") ? `<small class="experience-journey__unconfirmed">${esc(__("Potential route: no related records confirmed"))}</small>` : ""}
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
