"""Shared validation and read-only audit of company-specific configuration links."""
import frappe

# Only these documented defaults are company-scoped. Blank company on a
# policy/template remains valid for global defaults; posting accounts must
# belong to the selected company and be usable at the expected level.
COMPANY_LINK_FIELDS = (
    "default_budget_period", "default_budget_period_rule",
    "default_payroll_cost_policy", "default_cost_distribution_profile",
    "default_shared_cost_rule", "default_procurement_policy",
    "payroll_allocation_clearing_account", "payroll_allocation_rounding_account",
    "shared_cost_default_cost_center", "indirect_cost_expense_account",
    "indirect_cost_recovery_account", "payroll_account_group",
)

# The first six links were already validated before this release.
LEGACY_VALIDATED_FIELDS = set(COMPANY_LINK_FIELDS[:6])

GROUP_FIELDS = {"payroll_account_group"}
POSTING_FIELDS = {
    "payroll_allocation_clearing_account", "payroll_allocation_rounding_account",
    "shared_cost_default_cost_center", "indirect_cost_expense_account",
    "indirect_cost_recovery_account",
}


def invalid_company_links(doc):
    issues = []
    for fieldname in COMPANY_LINK_FIELDS:
        if not doc.meta.has_field(fieldname) or not doc.get(fieldname):
            continue
        df = doc.meta.get_field(fieldname)
        if not df or not df.options or not frappe.db.exists("DocType", df.options):
            continue
        meta = frappe.get_meta(df.options)
        if not meta.has_field("company"):
            continue
        fields = ["company"]
        if fieldname in GROUP_FIELDS | POSTING_FIELDS and meta.has_field("is_group"):
            fields.append("is_group")
        target = frappe.db.get_value(df.options, doc.get(fieldname), fields, as_dict=True)
        reason = None
        if not target:
            reason = "Missing Reference"
        elif target.company and target.company != doc.company:
            reason = "Different Company"
        elif fieldname in GROUP_FIELDS and "is_group" in fields and not target.is_group:
            reason = "Group Required"
        elif fieldname in POSTING_FIELDS and "is_group" in fields and target.is_group:
            reason = "Non-group Required"
        if reason:
            issues.append({"company": doc.company, "fieldname": fieldname, "label": df.label,
                           "value": doc.get(fieldname), "target_company": target.company if target else None,
                           "reason": reason})
    return issues
