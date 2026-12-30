from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import cint, getdate
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting

def grant_settings(company):
    return frappe._dict({
        "enabled": bool(cint(get_company_effective_setting("enable_grants_controls", company, default=0))),
        "require_funding_agreement": bool(cint(get_company_effective_setting("require_funding_agreement", company, default=1))),
        "require_budget_line": bool(cint(get_company_effective_setting("require_budget_line", company, default=1))),
        "agreement_behavior": get_company_effective_setting("default_funding_agreement_behavior", company, default="Explicit Only") or "Explicit Only",
    })

def validate_funding_agreement(name, company, project=None, on_date=None, *, new_commitment=False, enforce_eligibility=False):
    if not name: return None
    doc=frappe.get_doc("Funding Agreement",name)
    if doc.company != company: frappe.throw(_("Funding Agreement {0} does not belong to Company {1}.").format(name,company))
    if doc.docstatus != 1: frappe.throw(_("Funding Agreement {0} must be submitted.").format(name))
    if project and doc.project and doc.project != project: frappe.throw(_("Funding Agreement {0} does not belong to Project {1}.").format(name,project))
    day=getdate(on_date) if on_date else None
    if day and ((doc.start_date and getdate(doc.start_date)>day) or (doc.end_date and getdate(doc.end_date)<day)):
        frappe.throw(_("Funding Agreement {0} is not effective on {1}.").format(name,day))
    if new_commitment and doc.status != "Active":
        frappe.throw(_("Funding Agreement {0} is not available for new transactions.").format(name))
    if day and enforce_eligibility:
        if doc.get("eligibility_start_date") and day < getdate(doc.eligibility_start_date):
            frappe.throw(_("Funding Agreement is not yet eligible."))
        if doc.get("eligibility_end_date") and day > getdate(doc.eligibility_end_date):
            frappe.throw(_("Funding Agreement eligibility period has ended."))
    return doc

def resolve_funding_agreement(company, project, on_date, explicit=None):
    settings=grant_settings(company)
    if not settings.enabled: return explicit
    if explicit: return validate_funding_agreement(explicit,company,project,on_date,new_commitment=True,enforce_eligibility=True).name
    if settings.agreement_behavior != "Use Sole Eligible Agreement": return None
    if not project: return None
    rows=frappe.get_all("Funding Agreement",filters={"company":company,"project":project,"docstatus":1,"status":"Active"},fields=["name","start_date","end_date","eligibility_start_date","eligibility_end_date"],limit_page_length=0)
    day=getdate(on_date)
    eligible=[r.name for r in rows
              if all(not r.get(f) or getdate(r.get(f)) <= day for f in ("start_date","eligibility_start_date"))
              and all(not r.get(f) or getdate(r.get(f)) >= day for f in ("end_date","eligibility_end_date"))]
    if len(eligible)>1: frappe.throw(_("Multiple eligible Funding Agreements exist for Project {0}; select one explicitly.").format(project))
    return eligible[0] if eligible else None

def validate_budget_line(name, company, project=None, funding_agreement=None):
    if not name:return None
    doc=frappe.get_doc("Budget Line",name)
    project_company=frappe.db.get_value("Project",doc.project,"company")
    if project_company != company: frappe.throw(_("Budget Line {0} does not belong to Company {1}.").format(name,company))
    if project and doc.project != project: frappe.throw(_("Budget Line {0} does not belong to Project {1}.").format(name,project))
    if funding_agreement and doc.get("funding_agreement") != funding_agreement:
        frappe.throw(_("Budget Line is not linked to the selected Funding Agreement."))
    return doc


def require_budget_line_for_transaction(company, project=None, transaction_type=None):
    settings=grant_settings(company)
    return bool(settings.enabled and settings.require_budget_line and project and transaction_type in {"Procurement","Travel","Payroll","Shared Cost","Service Allowance","Accounting"})

def validate_controlled_budget_line(name, company, project=None, transaction_type=None):
    if require_budget_line_for_transaction(company,project,transaction_type) and not name:
        frappe.throw(_("Budget Line is required for this controlled {0} transaction.").format(transaction_type or "project"))
    return validate_budget_line(name,company,project) if name else None
