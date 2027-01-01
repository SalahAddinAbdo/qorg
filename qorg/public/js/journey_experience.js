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
        const evidence = (stage.evidence || []).filter((item) => item?.doctype && item?.name).slice(0, 3);
        // The open document belongs to its exact current stage, even if the
        // evidence adapter has not returned the source record yet.
        const frm = window.cur_frm;
        const isCurrent = stage.key === journey.current_stage;
        const sourceIsThisStage = stage.key === journey.viewed_stage && frm?.doc?.name && !frm.is_new?.() && frm.doctype === stage.doctype;
        const hasSource = evidence.some((item) => item.doctype === frm?.doctype && item.name === frm?.doc?.name);
        if (sourceIsThisStage && !hasSource) evidence.unshift({doctype: frm.doctype, name: frm.doc.name});
        const ids = evidence.slice(0, 3).map((item) => {
            const linkType = item.route_doctype || item.doctype;
            const linkName = item.route_name || item.name;
            const href = frappe.utils.get_form_link(linkType, linkName);
            return `<a href="${esc(href)}" title="${esc(item.doctype + ": " + item.name)}">${esc(item.name)}</a>`;
        }).join("");
        const count = Math.max(Number(stage.count || 0), (stage.evidence || []).length, evidence.length);
        const more = count > 3 ? `<span class="experience-journey__more">+${count - 3}</span>` : "";
        return `<span role="listitem" class="experience-journey__stage" data-stage-key="${esc(stage.key)}" data-state="${esc(stage.state)}" data-viewed="${stage.key === journey.viewed_stage ? "true" : "false"}" aria-current="${isCurrent ? "step" : "false"}" title="${esc(__(stage.state_reason || ""))}">
            <b>${esc(__(stage.label || stage.doctype || stage.key))}</b>
            <i aria-hidden="true"></i>
            ${ids ? `<span class="experience-journey__evidence">${ids}${more}</span>` : ""}
            <em>${esc(labels[stage.state] || __(stage.state || "planned"))}${stage.optional ? " · " + esc(__("Optional")) : ""}</em>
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
        const ordered = [...journeys].sort((a, b) => (a.applicability_status === "applicable" ? 0 : 1) - (b.applicability_status === "applicable" ? 0 : 1) || Number(Boolean(b.company_specific)) - Number(Boolean(a.company_specific)) || Number(Boolean(b.is_default && b.applicability_status !== "applicable")) - Number(Boolean(a.is_default && a.applicability_status !== "applicable")) || Number(a.priority || 100) - Number(b.priority || 100));
        const journey = ordered.find((item) => item.key === selectedKey) || ordered[0];
        if (!journey) { host.remove(); return; }
        const counts = journey.stages.reduce((result, stage) => { result[stage.state] = (result[stage.state] || 0) + 1; return result; }, {});
        const completed = Number(journey.completed_stages || 0);
        const total = Number(journey.total_stages ?? journey.stages.length);
        const percent = Math.max(0, Math.min(100, Number(journey.progress_percent || 0)));
        const choices = ordered.filter((item) => item.applicability_status !== "not_applicable");
        host.innerHTML = `
            <div class="experience-journey__compact-head">
                <div class="experience-journey__compact-title"><strong>${esc(__(journey.label))}</strong>
                    <small>${esc(__("Current"))}: ${esc(__(journey.current_stage_label || ""))}<span class="experience-journey__summary-count"> · ${completed}/${total} ${esc(__("completed"))}</span></small>
                </div>
                ${choices.length > 1 ? `<div class="experience-journey__selector" aria-label="${esc(__("Document journey"))}"></div>` : ""}

            </div>
            <div class="experience-journey__progress-labels"><span>${percent}%</span><span>100%</span></div>
            <div class="experience-journey__progress-track" role="progressbar" aria-label="${esc(__("Journey progress"))}" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}">
                <span class="experience-journey__progress-fill" style="width:${percent}%"></span>
            </div>
            ${graphMarkup(journey)}`;
        const mount = host.querySelector(".experience-journey__selector");
        if (mount && frappe.ui?.form?.make_control) {
            let picker;
            picker = frappe.ui.form.make_control({
                parent: $(mount),
                df: {
                    fieldname: "journey_selector", fieldtype: "Select", label: __("Document journey"),
                    options: choices.map(item => ({value: item.key, label: __(item.label) + (item.applicability_status === "candidate" ? " (" + __("Potential") + ")" : "")})),
                    default: journey.key, onchange: () => {
                        const key = picker?.get_value();
                        if (key && key !== journey.key) render(host, payload, key);
                    },
                }, render_input: true,
            });
            picker.refresh();
            if (picker.get_value() !== journey.key) picker.set_value(journey.key);
            picker.$input?.attr("aria-label", __("Document journey"));
        }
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
            if (token !== generation || frm.doc.name !== window.cur_frm?.doc?.name || frm.doctype !== window.cur_frm?.doctype) return;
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
