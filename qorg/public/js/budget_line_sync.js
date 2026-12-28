frappe.ui.form.on("Budget Line", {
    refresh(frm) {
        if (frm.is_new() || frm.is_dirty() || frm.doc.is_group || !frm.doc.project) return;
        if (!frappe.model.can_read("Budget")) return;
        frm.add_custom_button(__("Preview ERPNext Sync"), () => {
            frappe.prompt([{
                fieldname: "fiscal_year", label: __("Fiscal Year"), fieldtype: "Link",
                options: "Fiscal Year", reqd: 1
            }], (values) => {
                const args = {project: frm.doc.project, fiscal_year: values.fiscal_year};
                frappe.call({
                    method: "qorg.qorg.finance_period_control.budget_sync.preview_project_budget",
                    args, freeze: true,
                    callback: (r) => show_budget_sync_preview(frm, args, r.message)
                });
            }, __("Preview ERPNext Sync"));
        }, __("Budget"));
    }
});

function show_budget_sync_preview(frm, args, result) {
    if (!result) return;
    const rows = result.budgets || [];
    const esc = (value) => frappe.utils.escape_html(String(value ?? ""));
    const body = rows.map(row =>
        `<tr><td>${esc(row.account)}</td><td class="text-right">${esc(format_currency(row.budget_amount, result.currency))}</td><td>${esc(__(row.action))}</td><td>${esc(row.budget || "")}</td></tr>`
    ).join("");
    const message = rows.length
        ? `<p>${esc(__("Only draft Budgets will be created or updated. Review and submit them using the standard ERPNext process."))}</p><table class="table table-bordered"><thead><tr><th>${esc(__("Account"))}</th><th>${esc(__("Budget Amount"))}</th><th>${esc(__("Action"))}</th><th>${esc(__("ERPNext Budget"))}</th></tr></thead><tbody>${body}</tbody></table>`
        : esc(__("No positive approved period allocations to synchronize."));
    const dialog = new frappe.ui.Dialog({
        title: __("Preview ERPNext Sync"),
        fields: [{fieldname: "preview", fieldtype: "HTML", options: message}],
        size: "large"
    });
    const needs_create = rows.some(row => row.action === "Create Draft");
    if (rows.length && frappe.model.can_write("Budget") &&
        (!needs_create || frappe.model.can_create("Budget"))) {
        dialog.set_primary_action(__("Prepare ERPNext Budgets"), () => {
            frappe.confirm(__("Prepare or reconcile the listed Budgets without submitting them?"), () => {
                frappe.call({
                    method: "qorg.qorg.finance_period_control.budget_sync.sync",
                    type: "POST", args, freeze: true,
                    callback: (r) => {
                        dialog.hide();
                        const names = (r.message?.budgets || []).map(row => row.budget).filter(Boolean);
                        frappe.msgprint({
                            title: __("ERPNext Budgets"),
                            message: names.map(name => `<div><a href="/app/budget/${encodeURIComponent(name)}">${esc(name)}</a></div>`).join("") ||
                                esc(__("No positive approved period allocations to synchronize.")),
                            indicator: "green"
                        });
                        frm.reload_doc();
                    }
                });
            });
        });
    }
    dialog.show();
}
