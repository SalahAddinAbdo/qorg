(() => {
    "use strict";
    const ROOT_CLASS = "experience-document-context";
    let generation = 0;
    const escape = (value) => frappe.utils.escape_html(String(value ?? ""));

    function documentState(frm) {
        if (frm.is_new()) return {label: __("Draft"), tone: "draft"};
        if (frm.doc.docstatus === 2) return {label: __("Cancelled"), tone: "cancelled"};
        if (frm.doc.workflow_state) return {label: __(frm.doc.workflow_state), tone: "workflow"};
        if (frm.doc.status) return {label: __(frm.doc.status), tone: "status"};
        if (frm.doc.docstatus === 1) return {label: __("Submitted"), tone: "submitted"};
        return {label: __("Saved"), tone: "saved"};
    }

    function primaryTitle(frm) {
        return frm.doc.title || frm.doc.subject || frm.doc.employee_name || frm.doc.project_name || frm.doc.asset_name || frm.doc.name || __("New document");
    }

    function mountPoint(frm) {
        const wrapper = frm.page?.wrapper?.get?.(0) || frm.page?.wrapper?.[0];
        return wrapper?.querySelector(".form-layout, .form-page, .layout-main-section") || null;
    }

    function format(item, frm) {
        if (item.fieldtype === "Currency") return format_currency(item.value, frm.doc.currency || frappe.defaults.get_default("currency"));
        if (item.fieldtype === "Percent") return `${flt(item.value, 2)}%`;
        if (item.fieldtype === "Check") return item.value ? __("Yes") : __("No");
        if (item.fieldtype === "Date") return frappe.datetime.str_to_user(item.value);
        if (item.fieldtype === "Datetime") return frappe.datetime.str_to_user(item.value);
        return __(String(item.value));
    }

    function render(frm, payload = {}) {
        const mount = mountPoint(frm); if (!mount) return;
        let context = mount.querySelector(`:scope > .${ROOT_CLASS}`);
        if (!context) { context = document.createElement("section"); context.className = ROOT_CLASS; context.setAttribute("aria-label", __("Document context")); mount.prepend(context); }
        const state = documentState(frm);
        const summary = payload.summary || [];
        const attention = payload.attention || [];
        const related = payload.related || [];
        context.innerHTML = `
            <div class="experience-document-context__identity">
                <span class="experience-document-context__doctype">${escape(__(frm.doctype))}</span>
                <strong>${escape(primaryTitle(frm))}</strong>
                <span class="experience-document-context__state" data-tone="${escape(state.tone)}">${escape(state.label)}</span>
            </div>
            ${summary.length ? `<dl class="experience-document-context__facts">${summary.map((item) => `<div><dt>${escape(__(item.label))}</dt><dd>${escape(format(item, frm))}</dd></div>`).join("")}</dl>` : `<p class="experience-document-context__empty">${escape(__("No summary information available"))}</p>`}
            ${attention.length ? `<div class="experience-document-attention" aria-label="${escape(__("Needs attention"))}">${attention.map((item) => `<span data-severity="${escape(item.severity)}">${escape(__(item.label))}: ${escape(__(item.state))}</span>`).join("")}</div>` : ""}
            ${related.length ? `<div class="experience-document-related"><strong>${escape(__("Related documents"))}</strong><div>${related.slice(0, 8).map((item) => `<button type="button" class="btn btn-xs btn-default" data-doctype="${escape(item.doctype)}" data-name="${escape(item.name)}">${escape(__(item.label))}: ${escape(item.name)}</button>`).join("")}</div></div>` : ""}`;
        context.querySelectorAll("[data-doctype][data-name]").forEach((button) => button.addEventListener("click", () => frappe.set_route("Form", button.dataset.doctype, button.dataset.name)));
    }

    async function refresh() {
        const token = ++generation; const frm = window.cur_frm;
        document.querySelectorAll(`.${ROOT_CLASS}`).forEach((element) => { if (!frm || element.dataset.document !== `${frm.doctype}:${frm.doc?.name}`) element.remove(); });
        if (!frm || !frm.doc?.name) return;
        const mount = mountPoint(frm); if (!mount) return;
        let context = mount.querySelector(`:scope > .${ROOT_CLASS}`);
        if (!context) { context = document.createElement("section"); context.className = ROOT_CLASS; context.dataset.document = `${frm.doctype}:${frm.doc.name}`; context.setAttribute("aria-label", __("Document context")); mount.prepend(context); }
        if (frm.is_new()) { render(frm); return; }
        context.innerHTML = `<p class="experience-document-context__empty">${escape(__("Loading document context"))}</p>`;
        try {
            const response = await frappe.call({method: "qorg.qorg.experience.document_experience.get_document_experience", args: {doctype: frm.doctype, name: frm.doc.name}});
            if (token === generation && frm.doc.name === window.cur_frm?.doc?.name) render(frm, response.message || {});
        } catch (_error) {
            if (token === generation) render(frm);
        }
    }

    $(document).on("form-refresh", refresh);
    frappe.router?.on?.("change", () => { generation += 1; refresh(); });
})();
