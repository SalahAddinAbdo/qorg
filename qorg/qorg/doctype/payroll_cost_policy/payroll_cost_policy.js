frappe.ui.form.on("Payroll Cost Policy", {
  setup(frm) {
    frm.set_query("funding_agreement",()=>({filters:{company:frm.doc.company || "",donor:frm.doc.donor || ["is","set"],docstatus:1}}));
    frm.set_query("supersedes_policy",()=>({filters:{company:frm.doc.company || "",docstatus:1,name:["!=",frm.doc.name || ""]}}));
    frm.set_query("liability_account","liability_rules",()=>({filters:{company:frm.doc.company || "",is_group:0,disabled:0,root_type:"Liability"}}));
    frm.set_query("allocation_account","component_rules",()=>({filters:{company:frm.doc.company || "",is_group:0,disabled:0}}));
    frm.set_query("payment_account","liability_rules",()=>({filters:{company:frm.doc.company || "",is_group:0,disabled:0,account_type:["in",["Bank","Cash"]]}}));
    frm.set_query("fallback_project","component_rules",()=>({filters:{company:frm.doc.company || "",status:"Open"}}));
    frm.set_query("fallback_funding_agreement","component_rules",(doc,cdt,cdn)=>{const r=locals[cdt][cdn]; return r.fallback_project ? {filters:{company:frm.doc.company || "",project:r.fallback_project,docstatus:1}} : {filters:{name:["=",""]}};});
    frm.set_query("fallback_budget_line","component_rules",(doc,cdt,cdn)=>{const r=locals[cdt][cdn]; return r.fallback_project ? {filters:{project:r.fallback_project,is_group:0,status:"Approved"}} : {filters:{name:["=",""]}};});
  },
  company(frm) {
    if (!frm.doc.__islocal && frm.doc.docstatus!==0) return;
    frm.set_value("funding_agreement",null); frm.set_value("supersedes_policy",null);
    (frm.doc.component_rules || []).forEach(r=>["allocation_account","fallback_project","fallback_funding_agreement","fallback_budget_line"].forEach(f=>frappe.model.set_value(r.doctype,r.name,f,null)));
    (frm.doc.liability_rules || []).forEach(r=>["liability_account","payment_account"].forEach(f=>frappe.model.set_value(r.doctype,r.name,f,null)));
  },
  donor(frm) { frm.set_value("funding_agreement",null); }
});
frappe.ui.form.on("Payroll Component Rule", {
  salary_component(frm,cdt,cdn) { const r=locals[cdt][cdn]; if(!r.salary_component)return; frappe.db.get_value("Salary Component",r.salary_component,["is_statistical_component","do_not_include_in_total"]).then(x=>{const v=x.message||{};if((v.is_statistical_component||v.do_not_include_in_total)&&!r.cost_treatment)frappe.model.set_value(cdt,cdn,"cost_treatment","Informational");}); },
  cost_treatment(frm,cdt,cdn) { const r=locals[cdt][cdn]; const employee=["Allocable Earning","Employer Contribution"].includes(r.cost_treatment); frappe.model.set_value(cdt,cdn,"include_in_employee_cost",employee?1:0); if(!employee)frappe.model.set_value(cdt,cdn,"allocation_basis","Do Not Allocate"); },
  allocation_basis(frm,cdt,cdn) { const r=locals[cdt][cdn]; if(!["Basic Salary Allocation","Source Component Allocation"].includes(r.allocation_basis))frappe.model.set_value(cdt,cdn,"source_salary_component",null); },
  funding_treatment(frm,cdt,cdn) { const r=locals[cdt][cdn]; const t=r.funding_treatment; frappe.model.set_value(cdt,cdn,"requires_prior_approval",t==="Requires Approval"?1:0); if(t==="Eligible")frappe.model.set_value(cdt,cdn,"eligible_percentage",100); if(t==="Ineligible")frappe.model.set_value(cdt,cdn,"eligible_percentage",0); if(!["Partially Eligible","Ineligible"].includes(t))["fallback_project","fallback_funding_agreement","fallback_budget_line"].forEach(f=>frappe.model.set_value(cdt,cdn,f,null)); },
  default_party_type(frm,cdt,cdn) { frappe.model.set_value(cdt,cdn,"default_party",null); },
  fallback_project(frm,cdt,cdn) { frappe.model.set_value(cdt,cdn,"fallback_funding_agreement",null); frappe.model.set_value(cdt,cdn,"fallback_budget_line",null); },
  fallback_funding_agreement(frm,cdt,cdn) { frappe.model.set_value(cdt,cdn,"fallback_budget_line",null); }
});
frappe.ui.form.on("Payroll Liability Rule", {
  allocation_basis(frm,cdt,cdn) { if(locals[cdt][cdn].allocation_basis!=="Source Component Allocation")frappe.model.set_value(cdt,cdn,"source_salary_component",null); },
  enable_dimension_split(frm,cdt,cdn) { if(!locals[cdt][cdn].enable_dimension_split)["copy_project","copy_cost_center","copy_funding_dimensions","require_dimensions_on_payment"].forEach(f=>frappe.model.set_value(cdt,cdn,f,0)); },
  party_type(frm,cdt,cdn) { frappe.model.set_value(cdt,cdn,"party",null); }
});
