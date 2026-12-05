import frappe
from frappe import _
from frappe.utils import getdate
from .utils import stable_hash
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
def component_fingerprint(name):
    fields=["type","salary_component_abbr","condition","amount_based_on_formula","formula","depends_on_payment_days","is_tax_applicable","is_statistical_component","do_not_include_in_total","variable_based_on_taxable_salary"]
    meta=frappe.get_meta("Salary Component"); fields=[x for x in fields if meta.has_field(x)]
    return stable_hash(frappe.db.get_value("Salary Component",name,fields,as_dict=True) or {})
def _validate_account(account, company, label, root_type=None, account_types=None):
    if not account:
        return
    values=frappe.db.get_value("Account",account,["company","is_group","disabled","root_type","account_type"],as_dict=True)
    if not values or values.company!=company or values.is_group or values.disabled:
        frappe.throw(_("{0} must be an enabled leaf Account belonging to Company {1}.").format(label,company))
    if root_type and values.root_type!=root_type:
        frappe.throw(_("{0} must have Root Type {1}.").format(label,root_type))
    if account_types and values.account_type not in account_types:
        frappe.throw(_("{0} must have Account Type {1}.").format(label,", ".join(account_types)))

def _validate_fallback(rule, company):
    project=rule.fallback_project; agreement=rule.fallback_funding_agreement; line=rule.fallback_budget_line
    if agreement and not project: frappe.throw(_("Fallback Project is required before Fallback Funding Agreement."))
    if line and not project: frappe.throw(_("Fallback Project is required before Fallback Budget Line."))
    if project:
        project_company=frappe.db.get_value("Project",project,"company")
        if project_company!=company: frappe.throw(_("Fallback Project must belong to Company {0}.").format(company))
    if agreement:
        values=frappe.db.get_value("Funding Agreement",agreement,["company","project","docstatus"],as_dict=True)
        if not values or values.company!=company or values.project!=project or values.docstatus!=1:
            frappe.throw(_("Fallback Funding Agreement must be submitted and belong to the selected Company and Project."))
    if line:
        values=frappe.db.get_value("Budget Line",line,["project","is_group","status"],as_dict=True)
        if not values or values.project!=project or values.is_group or values.status!="Approved":
            frappe.throw(_("Fallback Budget Line must be an approved leaf line belonging to the selected Project."))

def validate_policy(doc):
    if doc.effective_to and getdate(doc.effective_to)<getdate(doc.effective_from): frappe.throw(_("Effective To cannot precede Effective From."))
    seen=set()
    for rule in doc.component_rules or []:
        if rule.salary_component in seen: frappe.throw(_("Duplicate Salary Component: {0}").format(rule.salary_component))
        seen.add(rule.salary_component)
        rule.requires_prior_approval = 1 if rule.funding_treatment=="Requires Approval" else 0
        if rule.funding_treatment=="Eligible": rule.eligible_percentage=100
        if rule.funding_treatment=="Ineligible": rule.eligible_percentage=0
        if rule.cost_treatment in ("Allocable Earning", "Employer Contribution"):
            rule.include_in_employee_cost = 1
        elif rule.cost_treatment in ("Employee Deduction", "Statutory Liability", "Balance Sheet Deduction", "Informational", "Excluded"):
            rule.include_in_employee_cost = 0
        if rule.default_party and not rule.default_party_type:
            frappe.throw(_("Default Party Type is required when a Default Party is set for {0}.").format(rule.salary_component))
        if rule.allocation_basis not in ("Basic Salary Allocation", "Source Component Allocation"): rule.source_salary_component=None
        if rule.cost_treatment in ("Employee Deduction", "Statutory Liability", "Balance Sheet Deduction") and rule.allocation_basis != "Do Not Allocate":
            rule.allocation_basis = "Do Not Allocate"
        if rule.funding_treatment not in ("Partially Eligible", "Ineligible"):
            rule.fallback_project=rule.fallback_funding_agreement=rule.fallback_budget_line=None
        _validate_account(rule.allocation_account,doc.company,_('Allocation Account'))
        if rule.default_party and rule.default_party_type and not frappe.db.exists(rule.default_party_type,rule.default_party):
            frappe.throw(_("Default Party {0} does not exist in {1}.").format(rule.default_party,rule.default_party_type))
        _validate_fallback(rule,doc.company)
        rule.component_fingerprint=component_fingerprint(rule.salary_component)
        if rule.funding_treatment=="Partially Eligible" and not (0<=float(rule.eligible_percentage or 0)<100): frappe.throw(_("Partially eligible rules require a percentage below 100."))
        if rule.allocation_basis in ("Basic Salary Allocation", "Source Component Allocation") and not rule.source_salary_component: frappe.throw(_("Source Salary Component is required."))
    liability_seen=set()
    for rule in doc.liability_rules or []:
        if rule.salary_component in liability_seen:
            frappe.throw(_("Duplicate Payroll Liability Rule for Salary Component: {0}").format(rule.salary_component))
        liability_seen.add(rule.salary_component)
        if rule.party and not rule.party_type:
            frappe.throw(_("Party Type is required when a Party is set for liability component {0}.").format(rule.salary_component))
        _validate_account(rule.liability_account,doc.company,_('Liability Account'),root_type="Liability")
        _validate_account(rule.payment_account,doc.company,_('Payment Account'),account_types=("Bank","Cash"))
        if rule.party and rule.party_type and not frappe.db.exists(rule.party_type,rule.party):
            frappe.throw(_("Liability Party {0} does not exist in {1}.").format(rule.party,rule.party_type))
        if rule.effective_from and rule.effective_to and getdate(rule.effective_to) < getdate(rule.effective_from):
            frappe.throw(_("Liability rule Effective To cannot precede Effective From for {0}.").format(rule.salary_component))
    if doc.funding_agreement:
        fa=frappe.db.get_value("Funding Agreement",doc.funding_agreement,["company","donor"],as_dict=True)
        if not fa or fa.company!=doc.company or (doc.donor and fa.donor!=doc.donor): frappe.throw(_("Funding Agreement must belong to the selected Company and Donor."))
    if doc.supersedes_policy:
        if doc.supersedes_policy==doc.name: frappe.throw(_("A policy cannot supersede itself."))
        prior=frappe.db.get_value("Payroll Cost Policy",doc.supersedes_policy,["company","effective_from"],as_dict=True)
        if not prior or prior.company!=doc.company: frappe.throw(_("Superseded Policy must belong to the same Company."))
        if prior.effective_from and getdate(prior.effective_from)>=getdate(doc.effective_from): frappe.throw(_("Superseded Policy must start before the new policy."))
    for rule in doc.liability_rules or []:
        if rule.allocation_basis=="Source Component Allocation" and not rule.source_salary_component: frappe.throw(_("Source Salary Component is required for Source Component Allocation."))
        if not rule.enable_dimension_split:
            rule.copy_project=rule.copy_cost_center=rule.copy_funding_dimensions=rule.require_dimensions_on_payment=0
    if (doc.maximum_journal_entry_rows or 0) < 10:
        frappe.throw(_("Maximum Journal Entry Rows must be at least 10."))
    doc.fingerprint=stable_hash({
        "journal_entry_detail_level": doc.journal_entry_detail_level,
        "maximum_journal_entry_rows": doc.maximum_journal_entry_rows,
        "component_rules": [r.as_dict() for r in doc.component_rules or []],
        "liability_rules": [r.as_dict() for r in doc.liability_rules or []],
        "company": doc.company,
        "effective_from": doc.effective_from,
        "effective_to": doc.effective_to,
    })
def activate_policy(doc):
    doc.db_set("status","Active",update_modified=False)
    if doc.supersedes_policy: frappe.db.set_value("Payroll Cost Policy",doc.supersedes_policy,"status","Superseded",update_modified=False)
def cancel_policy(doc): doc.db_set("status","Expired",update_modified=False)
def effective_policy(company,on_date,funding_agreement=None,donor=None):
    base={"company":company,"docstatus":1,"effective_from":["<=",on_date]}
    candidates=frappe.get_all("Payroll Cost Policy",filters=base,fields=["name","funding_agreement","donor","priority","effective_to"],order_by="priority desc",limit_page_length=0)
    valid=[]
    for row in candidates:
        if row.effective_to and getdate(row.effective_to)<getdate(on_date): continue
        score=0
        if row.funding_agreement:
            if row.funding_agreement!=funding_agreement: continue
            score=300
        elif row.donor:
            if row.donor!=donor: continue
            score=200
        else: score=100
        valid.append((score, int(row.priority or 0), row.name))
    if valid:
        valid.sort(reverse=True)
        best_precedence = valid[0][:2]
        tied = sorted(name for specificity, priority, name in valid if (specificity, priority) == best_precedence)
        if len(tied) > 1:
            frappe.throw(_("Conflicting Payroll Cost Policies with the same effective precedence: {0}").format(", ".join(tied)))
        return frappe.get_doc("Payroll Cost Policy", tied[0])
    fallback = get_company_effective_setting("default_payroll_cost_policy", company)
    if not fallback:
        return None
    policy = frappe.get_doc("Payroll Cost Policy", fallback)
    if policy.company != company or policy.docstatus != 1 or policy.status != "Active":
        return None
    if policy.effective_from and getdate(policy.effective_from) > getdate(on_date):
        return None
    if policy.effective_to and getdate(policy.effective_to) < getdate(on_date):
        return None
    return policy
