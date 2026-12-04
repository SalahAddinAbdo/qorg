frappe.ui.form.on("Budget Control Settings", {
  setup(frm) {
    frm.set_query("account", "account_rules", (doc, cdt, cdn) => {
      const row=locals[cdt][cdn]; const filters={company:row.company || "",disabled:0};
      if (!row.include_descendants) filters.is_group=0; return {filters};
    });
  },
  use_account_rules(frm) { frm.refresh_field("account_rule_mode"); frm.refresh_field("account_rules"); },
  enable_utilization_alerts(frm) { ["alert_cooldown_hours","minimum_increase","recipient_roles","additional_recipients"].forEach(f=>frm.refresh_field(f)); }
});
frappe.ui.form.on("Budget Actual Account Rule", {
  account_rules_add(frm, cdt, cdn) {
    const rows=frm.doc.account_rules || []; const row=locals[cdt][cdn]; const prior=rows.length>1 ? rows[rows.length-2] : null;
    frappe.model.set_value(cdt,cdn,"company",prior?.company || frappe.defaults.get_user_default("Company") || "");
  },
  company(frm,cdt,cdn) { frappe.model.set_value(cdt,cdn,"account",null); },
  include_descendants(frm,cdt,cdn) {
    const row=locals[cdt][cdn]; frm.refresh_field("account_rules");
    if (!row.include_descendants && row.account) frappe.db.get_value("Account",row.account,"is_group").then(r=>{if(r.message?.is_group) frappe.model.set_value(cdt,cdn,"account",null);});
  }
});
