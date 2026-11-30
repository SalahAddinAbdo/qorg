(() => {
    const esc = frappe.utils.escape_html;
    function render(frm) {
        const field = frm.fields_dict.qorg_project_work_html;
        if (!field || frm.is_new()) return;
        const root = $(field.wrapper).html(`<div class="qorg-insights-empty">${__("Loading...")}</div>`);
        frappe.call({ method: "qorg.qorg.project_management.employee_insights.get_employee_project_insights", args: { employee: frm.doc.name } })
            .then(r => {
                const d = r.message || {}, s = d.task_summary || {};
                const cards = [[__("Assigned Tasks"), s.total || 0], [__("Open Tasks"), s.open || 0], [__("Overdue Tasks"), s.overdue || 0], [__("Average Progress"), `${flt(s.average_progress || 0, 2)}%`], [__("Active Project Roles"), (d.projects || []).length]]
                    .map(x => `<div class="qorg-insight-card"><div class="qorg-insight-label">${esc(x[0])}</div><div class="qorg-insight-value">${x[1]}</div></div>`).join("");
                const projects = (d.projects || []).map(x => `<tr><td><button class="btn btn-link btn-xs qorg-link" data-dt="Project" data-dn="${esc(x.project)}">${esc(x.project_name || x.project)}</button></td><td>${esc(__(x.project_role || ""))}</td><td>${esc(x.assignment_start_date || "")}</td><td>${esc(x.assignment_end_date || "")}</td></tr>`).join("");
                const tasks = (d.tasks || []).map(x => `<tr><td><button class="btn btn-link btn-xs qorg-link" data-dt="Task" data-dn="${esc(x.name)}">${esc(x.subject || x.name)}</button></td><td>${esc(x.project || "")}</td><td>${esc(__(x.status || ""))}</td><td>${esc(x.exp_end_date || "")}</td><td>${flt(x.progress || 0)}%</td></tr>`).join("");
                root.html(`<div class="qorg-insight-grid">${cards}</div><h4>${__("Project Roles")}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Project")}</th><th>${__("Role")}</th><th>${__("From")}</th><th>${__("To")}</th></tr></thead><tbody>${projects || `<tr><td colspan="4" class="text-muted">${__("No active project roles found.")}</td></tr>`}</tbody></table></div><h4>${__("Assigned Tasks")}</h4><div class="table-responsive"><table class="table table-bordered"><thead><tr><th>${__("Task")}</th><th>${__("Project")}</th><th>${__("Status")}</th><th>${__("End Date")}</th><th>${__("Progress")}</th></tr></thead><tbody>${tasks || `<tr><td colspan="5" class="text-muted">${__("No assigned tasks found.")}</td></tr>`}</tbody></table></div>`);
                root.off(".qorgInsights");
            root.on("click.qorgInsights", ".qorg-link", e => frappe.set_route("Form", e.currentTarget.dataset.dt, e.currentTarget.dataset.dn));
            }).catch(e => root.html(`<div class="qorg-insights-error">${esc(e.message || __("Unable to load employee project information."))}</div>`));
    }
    frappe.ui.form.on("Employee", { refresh: render, qorg_project_work_tab: render });
})();
