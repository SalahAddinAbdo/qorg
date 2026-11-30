(() => {
    const esc = frappe.utils.escape_html;
    const money = (value, currency) => value === null || value === undefined
        ? "—" : format_currency(value, currency || undefined);
    const route = (doctype, name) => frappe.set_route("Form", doctype, name);
    const stateClass = (state) => ({
        "Completed": "green", "Blocked": "red", "Rejected": "red", "Cancelled": "gray",
        "Pending": "orange", "Partially Completed": "orange", "In Progress": "blue",
    }[state] || "gray");

    function loading(wrapper) {
        wrapper.html(`<div class="qorg-insights-empty">${__("Loading...")}</div>`);
    }
    function error(wrapper, message) {
        wrapper.html(`<div class="qorg-insights-error">${esc(message || __("Unable to load project information."))}</div>`);
    }
    function card(label, value, detail = "") {
        return `<div class="qorg-insight-card"><div class="qorg-insight-label">${esc(label)}</div>
            <div class="qorg-insight-value">${value}</div>${detail ? `<div class="qorg-insight-detail">${esc(detail)}</div>` : ""}</div>`;
    }

    async function renderOperationalSummary(frm, root) {
        const r = await frappe.call({ method: "qorg.qorg.project_management.overview_api.get_project_operational_summary", args: { project: frm.doc.name } });
        const sections = (r.message || {}).sections || {}, tasks = sections.tasks || {}, activities = sections.activities || {}, risks = sections.risks || {};
        return `<div class="qorg-insight-grid">${[
            [__("Task Progress"), `${flt(tasks.average_progress || 0, 2)}%`, __("{0} tasks", [tasks.total || 0])],
            [__("Overdue Tasks"), tasks.overdue === undefined ? "—" : tasks.overdue, __("{0} unassigned", [tasks.unassigned || 0])],
            [__("Physical Progress"), `${flt(activities.weighted_progress || 0, 2)}%`, __("{0} activities", [activities.total || 0])],
            [__("Delayed Activities"), activities.delayed === undefined ? "—" : activities.delayed, __("{0} critical", [activities.critical || 0])],
            [__("Open Risks"), risks.open === undefined ? "—" : risks.open, __("{0} critical, {1} high", [risks.critical || 0, risks.high || 0])],
        ].map(x => card(x[0], x[1], x[2])).join("")}</div>`;
    }

    async function renderOperations(frm) {
        const field = frm.fields_dict.qorg_operations_html;
        if (!field || frm.is_new()) return;
        const root = $(field.wrapper); loading(root);
        try {
            const r = await frappe.call({
                method: "qorg.qorg.project_management.insights_api.get_project_task_rows",
                args: { project: frm.doc.name, page_length: 50, ...(frm.__qorg_task_filter || {}) },
            });
            const data = r.message || { rows: [], total: 0 };
            const rows = data.rows.map(row => {
                const employee = row.assigned_employee;
                const assignee = employee
                    ? `<button class="btn btn-link btn-xs qorg-link" data-dt="Employee" data-dn="${esc(employee.name)}">${esc(employee.employee_name || employee.name)}</button>`
                    : `<span class="text-muted">${__("Unassigned")}</span>`;
                return `<tr><td><button class="btn btn-link btn-xs qorg-link" data-dt="Task" data-dn="${esc(row.name)}">${esc(row.subject || row.name)}</button></td>
                    <td>${assignee}</td><td><span class="indicator-pill ${stateClass(row.status)}">${esc(__(row.status || ""))}</span></td>
                    <td>${esc(row.priority || "")}</td><td>${esc(row.exp_end_date || "")}</td><td>${flt(row.progress || 0)}%</td></tr>`;
            }).join("");
            const summary = await renderOperationalSummary(frm, root);
            root.html(`${summary}<div class="qorg-insights-head"><h4>${__("Project Tasks")}</h4><span>${__("{0} tasks", [data.total])}</span></div>
                <div class="qorg-filter-row"><input class="form-control qorg-assignee-filter" placeholder="${esc(__("Employee or user"))}">
                <button class="btn btn-default btn-sm qorg-task-filter">${__("Filter")}</button>
                <button class="btn btn-default btn-sm qorg-task-unassigned">${__("Unassigned")}</button></div>
                <div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Task")}</th><th>${__("Assigned To")}</th>
                <th>${__("Status")}</th><th>${__("Priority")}</th><th>${__("End Date")}</th><th>${__("Progress")}</th></tr></thead>
                <tbody>${rows || `<tr><td colspan="6" class="text-muted">${__("No tasks found.")}</td></tr>`}</tbody></table></div>`);
            root.off(".qorgInsights");
            root.on("click.qorgInsights", ".qorg-link", e => route(e.currentTarget.dataset.dt, e.currentTarget.dataset.dn));
            const reload = (extra) => {
                frm.__qorg_task_filter = extra;
                renderOperations(frm);
            };
            root.on("click.qorgInsights", ".qorg-task-filter", () => reload({ assigned_to: root.find(".qorg-assignee-filter").val() }));
            root.on("click.qorgInsights", ".qorg-task-unassigned", () => reload({ unassigned: 1 }));
        } catch (e) { error(root, e.message); }
    }

    async function renderFinance(frm) {
        const field = frm.fields_dict.qorg_finance_html;
        if (!field || frm.is_new()) return;
        const root = $(field.wrapper); loading(root);
        try {
            const r = await frappe.call({ method: "qorg.qorg.project_management.insights_api.get_project_finance_summary", args: { project: frm.doc.name } });
            const data = r.message || {};
            const groups = data.currency_groups || [];
            const cards = groups.map(group => {
                const k = group.kpis || {}, currency = group.currency;
                return `<section class="qorg-currency-group"><h5>${esc(currency || __("Currency not set"))}</h5><div class="qorg-insight-grid">${[
                    [__("Approved Budget"), money(k.approved_budget, currency)], [__("Open Commitment"), money(k.open_commitment, currency)],
                    [__("Posted Actual"), money(k.posted_actual, currency)], [__("Available Balance"), money(k.available_balance, currency)],
                    [__("Utilization"), k.utilization_percent === undefined ? "—" : `${flt(k.utilization_percent, 2)}%`],
                ].map(x => card(x[0], x[1])).join("")}</div></section>`;
            }).join("") || `<div class="qorg-insights-empty">${__("No readable financial summary was found.")}</div>`;
            const rows = (data.budget_lines || []).map(line => `<tr><td><button class="btn btn-link btn-xs qorg-link" data-dt="Budget Line" data-dn="${esc(line.name)}">${esc(line.name1 || line.budget_line || line.name)}</button></td>
                <td>${esc(line.status || "")}</td><td>${money(line.line_cost, line.currency)}</td><td>${money(line.projected_commitment, line.currency)}</td>
                <td>${money(line.projected_actual, line.currency)}</td><td>${money(line.projected_available, line.currency)}</td></tr>`).join("");
            root.html(`${cards}<h4>${__("Budget Lines")}</h4><div class="table-responsive"><table class="table table-bordered">
                <thead><tr><th>${__("Budget Line")}</th><th>${__("Status")}</th><th>${__("Budget")}</th><th>${__("Commitment")}</th><th>${__("Actual")}</th><th>${__("Available")}</th></tr></thead>
                <tbody>${rows || `<tr><td colspan="6" class="text-muted">${__("No readable budget lines were found.")}</td></tr>`}</tbody></table></div>`);
            root.off(".qorgInsights");
            root.on("click.qorgInsights", ".qorg-link", e => route(e.currentTarget.dataset.dt, e.currentTarget.dataset.dn));
        } catch (e) { error(root, e.message); }
    }

    async function renderCycles(frm, selectedCycle = null) {
        const field = frm.fields_dict.qorg_cycles_html;
        if (!field || frm.is_new()) return;
        const root = $(field.wrapper);
        const cycle = selectedCycle || frm.__qorg_cycle || "Procurement";
        frm.__qorg_cycle = cycle;
        loading(root);
        try {
            const [cycleResult, namesResult] = await Promise.all([
                frappe.call({ method: "qorg.qorg.document_cycles.api.get_project_document_cycles", args: { project: frm.doc.name, cycle } }),
                frappe.call({ method: "qorg.qorg.document_cycles.api.get_available_project_cycles", args: { project: frm.doc.name } }),
            ]);
            const data = cycleResult.message || {}, s = data.summary || {};
            const availableCycles = namesResult.message || ["Procurement"];
            const cards = [[__("Documents"), s.total || 0], [__("Active"), s.active || 0], [__("Completed"), s.completed || 0],
                [__("Blocked"), s.blocked || 0], [__("Overdue"), s.overdue || 0], [__("Exceptions"), s.exceptions || 0]].map(x => card(x[0], x[1])).join("");
            const rows = (data.nodes || []).map(node => `<tr><td>${esc(__(node.stage))}</td><td>${esc(node.doctype)}</td>
                <td><button class="btn btn-link btn-xs qorg-link" data-dt="${esc(node.doctype)}" data-dn="${esc(node.name)}">${esc(node.name)}</button></td>
                <td><span class="indicator-pill ${stateClass(node.normalized_status)}">${esc(__(node.normalized_status))}</span></td>
                <td>${esc(node.date || "")}</td><td>${node.amount === null ? "—" : money(node.amount, node.currency)}</td></tr>`).join("");
            const findings = (data.findings || []).map(f => `<li><strong>${esc(__(f.severity))}</strong>: ${esc(__(f.message))}</li>`).join("");
            const cycleButtons = availableCycles.map(name =>
                `<button class="btn btn-sm ${name === cycle ? "btn-primary" : "btn-default"} qorg-cycle-select" data-cycle="${esc(name)}">${esc(__(name))}</button>`
            ).join("");
            root.html(`<div class="qorg-insights-head"><h4>${esc(__(cycle))}</h4><div class="qorg-cycle-selector">${cycleButtons}</div></div><div class="qorg-insight-grid">${cards}</div>
                <div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Stage")}</th><th>${__("Document Type")}</th><th>${__("Document")}</th>
                <th>${__("Cycle Status")}</th><th>${__("Date")}</th><th>${__("Amount")}</th></tr></thead><tbody>${rows || `<tr><td colspan="6" class="text-muted">${__("No linked procurement documents were found.")}</td></tr>`}</tbody></table></div>
                ${findings ? `<div class="qorg-cycle-findings"><h5>${__("Cycle Findings")}</h5><ul>${findings}</ul></div>` : ""}`);
            root.off(".qorgInsights");
            root.on("click.qorgInsights", ".qorg-link", e => route(e.currentTarget.dataset.dt, e.currentTarget.dataset.dn));
            root.on("click.qorgInsights", ".qorg-cycle-select", e => renderCycles(frm, e.currentTarget.dataset.cycle));
        } catch (e) { error(root, e.message); }
    }

    frappe.ui.form.on("Project", {
        refresh(frm) { renderOperations(frm); renderFinance(frm); renderCycles(frm); },
        qorg_operations_tab(frm) { renderOperations(frm); },
        qorg_finance_tab(frm) { renderFinance(frm); },
        qorg_cycles_tab(frm) { renderCycles(frm); },
    });
})();
