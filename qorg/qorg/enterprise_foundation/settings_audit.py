from __future__ import annotations

import frappe
from frappe.utils import getdate

COMPANY_LINK_FIELDS = (
    "default_budget_period", "default_budget_period_rule",
    "default_payroll_cost_policy", "default_cost_distribution_profile",
"default_shared_cost_rule", "default_procurement_policy",
)

@frappe.whitelist()
def audit_settings_consolidation():
    frappe.only_for("System Manager")
    result = {"missing_company_settings": [], "disabled_company_settings": [], "invalid_company_links": [], "inactive_compatibility_values": [], "legacy_company_values": [], "signature_scope_conflicts": [], "duplicate_company_settings": [], "legacy_setting_conflicts": [], "budget_rule_conflicts": []}
    if not frappe.db.exists("DocType", "Company Feature Settings"):
        result["missing_doctype"] = True
        return result
    for company in frappe.get_all("Company", pluck="name"):
        names = frappe.get_all(
            "Company Feature Settings",
            filters={"company": company},
            pluck="name",
            order_by="creation asc",
            limit_page_length=0,
        )
        if not names:
            result["missing_company_settings"].append(company)
            continue
        if len(names) > 1:
            result["duplicate_company_settings"].append(
                {"company": company, "records": names}
            )
        doc = frappe.get_doc("Company Feature Settings", names[0])
        if not doc.enabled:
            result["disabled_company_settings"].append(company)
        for fieldname in COMPANY_LINK_FIELDS:
            if not doc.meta.has_field(fieldname) or not doc.get(fieldname):
                continue
            field = doc.meta.get_field(fieldname)
            target_company = frappe.db.get_value(field.options, doc.get(fieldname), "company") if frappe.get_meta(field.options).has_field("company") else None
            if target_company and target_company != company:
                result["invalid_company_links"].append({"company": company, "fieldname": fieldname, "value": doc.get(fieldname), "target_company": target_company})
    legacy_fields=("qorg_enable_period_budget_control","qorg_default_budget_period","qorg_commitment_control_action","custom_enable_payroll_allocation","custom_require_full_payroll_allocation","custom_payroll_allocation_clearing_account","custom_payroll_allocation_rounding_account","custom_enable_shared_cost_allocation","custom_shared_cost_default_cost_center","custom_indirect_cost_expense_account","custom_indirect_cost_recovery_account")
    meta=frappe.get_meta("Company")
    for company in frappe.get_all("Company",pluck="name"):
        for fieldname in legacy_fields:
            if meta.has_field(fieldname):
                value=frappe.db.get_value("Company",company,fieldname)
                if value not in (None,""):result["legacy_company_values"].append({"company":company,"fieldname":fieldname,"value":value})
    legacy_map={"qorg_enable_period_budget_control":"enable_budget_control","qorg_default_budget_period":"default_budget_period","qorg_commitment_control_action":"commitment_control_action","custom_enable_payroll_allocation":"enable_payroll_allocation","custom_require_full_payroll_allocation":"require_full_payroll_allocation","custom_payroll_allocation_clearing_account":"payroll_allocation_clearing_account","custom_payroll_allocation_rounding_account":"payroll_allocation_rounding_account","custom_enable_shared_cost_allocation":"enable_shared_cost_allocation","custom_shared_cost_default_cost_center":"shared_cost_default_cost_center","custom_indirect_cost_expense_account":"indirect_cost_expense_account","custom_indirect_cost_recovery_account":"indirect_cost_recovery_account"}
    for item in result["legacy_company_values"]:
        settings_name=frappe.db.get_value("Company Feature Settings",{"company":item["company"]},"name")
        if not settings_name: continue
        new_field=legacy_map.get(item["fieldname"]);new_value=frappe.db.get_value("Company Feature Settings",settings_name,new_field) if new_field else None
        if new_value not in (None,"","Use Global") and str(new_value)!=str(item["value"]): result["legacy_setting_conflicts"].append({**item,"new_fieldname":new_field,"new_value":new_value})
    settings=frappe.get_single("Budget Control Settings") if frappe.db.exists("DocType","Budget Control Settings") else None
    rules=list(settings.account_rules or []) if settings else []
    for i,left in enumerate(rules):
        if not left.enabled: continue
        for right in rules[i+1:]:
            if not right.enabled or (left.company,left.account,left.recognition_type,left.priority or 0)!=(right.company,right.account,right.recognition_type,right.priority or 0): continue
            ls=getdate(left.effective_from) if left.effective_from else None;le=getdate(left.effective_to) if left.effective_to else None;rs=getdate(right.effective_from) if right.effective_from else None;re=getdate(right.effective_to) if right.effective_to else None
            if (not le or not rs or rs<=le) and (not re or not ls or ls<=re): result["budget_rule_conflicts"].append({"rule_a":left.name,"rule_b":right.name,"company":left.company,"account":left.account,"recognition_type":left.recognition_type,"priority":left.priority})
    signatures=frappe.get_all("Employee Signature Configuration",filters={"enabled":1},fields=["name","document_type","company","print_format","priority","effective_from","effective_to"],limit_page_length=0)
    for i,left in enumerate(signatures):
        for right in signatures[i+1:]:
            if (left.document_type,left.company or "",left.print_format or "",left.priority or 0)!=(right.document_type,right.company or "",right.print_format or "",right.priority or 0): continue
            ls=getdate(left.effective_from) if left.effective_from else None;le=getdate(left.effective_to) if left.effective_to else None;rs=getdate(right.effective_from) if right.effective_from else None;re=getdate(right.effective_to) if right.effective_to else None
            if (not le or not rs or rs<=le) and (not re or not ls or ls<=re): result["signature_scope_conflicts"].append({"configuration_a":left.name,"configuration_b":right.name,"document_type":left.document_type,"company":left.company,"print_format":left.print_format,"priority":left.priority})
    result["ok"] = not any(result[key] for key in ("missing_company_settings", "duplicate_company_settings", "invalid_company_links", "legacy_setting_conflicts", "budget_rule_conflicts", "signature_scope_conflicts"))
    return result
