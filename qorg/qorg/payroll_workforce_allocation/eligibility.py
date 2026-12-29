import frappe
from frappe import _
from frappe.utils import flt,getdate
from .calculation import eligible_split

def donor_for_agreement(agreement):
    if not agreement:return None
    meta=frappe.get_meta("Funding Agreement")
    for field in ("donor","funding_source","primary_donor"):
        if meta.has_field(field):
            value=frappe.db.get_value("Funding Agreement",agreement,field)
            if value:return value
def _value(doc,names):
    for name in names:
        if doc.meta.has_field(name) and doc.get(name) not in (None,""):return doc.get(name)
def _issue(code,message,reference_type=None,reference=None):return {"code":code,"message":message,"reference_type":reference_type,"reference":reference}
def _project_issues(name,on_date,company):
    out=[]
    if not name:return [_issue("MISSING_PROJECT",_("Project is required."),"Project",name)]
    doc=frappe.get_doc("Project",name)
    if company and doc.get("company") and doc.company!=company:out.append(_issue("PROJECT_COMPANY",_("Project belongs to another company."),"Project",name))
    status=doc.get("status")
    if status in ("Cancelled","Completed","Closed"):out.append(_issue("PROJECT_CLOSED",_("Project is not open for payroll allocation."),"Project",name))
    start=_value(doc,("expected_start_date","start_date","custom_start_date"));end=_value(doc,("expected_end_date","end_date","custom_end_date"))
    if start and getdate(on_date)<getdate(start):out.append(_issue("PROJECT_NOT_STARTED",_("Payroll date precedes the Project start date."),"Project",name))
    if end and getdate(on_date)>getdate(end):out.append(_issue("PROJECT_ENDED",_("Payroll date exceeds the Project end date."),"Project",name))
    for field in ("custom_closure_status","closure_status","custom_project_closure_status"):
        if doc.meta.has_field(field) and doc.get(field) in ("Closed","Final Closed","Locked"):out.append(_issue("PROJECT_CLOSURE_LOCK",_("Project closure prevents new payroll allocation."),"Project",name));break
    return out
def _agreement_issues(name,project,on_date,company=None):
    if not name:return []
    out=[];doc=frappe.get_doc("Funding Agreement",name)
    if doc.docstatus!=1:out.append(_issue("AGREEMENT_NOT_SUBMITTED",_("Funding Agreement is not submitted."),"Funding Agreement",name))
    if company and doc.get("company") != company:out.append(_issue("AGREEMENT_COMPANY",_("Funding Agreement belongs to another Company."),"Funding Agreement",name))
    status=_value(doc,("status","funding_status","agreement_status"))
    if status != "Active":out.append(_issue("AGREEMENT_INACTIVE",_("Funding Agreement is not active."),"Funding Agreement",name))
    linked=_value(doc,("project","operating_project"))
    if linked and project and linked!=project:out.append(_issue("AGREEMENT_PROJECT",_("Funding Agreement is not linked to the selected Project."),"Funding Agreement",name))
    start=_value(doc,("eligibility_start_date","start_date","valid_from"));end=_value(doc,("eligibility_end_date","end_date","valid_to"))
    if start and getdate(on_date)<getdate(start):out.append(_issue("AGREEMENT_NOT_ELIGIBLE",_("Funding Agreement is not yet eligible."),"Funding Agreement",name))
    if end and getdate(on_date)>getdate(end):out.append(_issue("AGREEMENT_EXPIRED",_("Funding Agreement eligibility period has ended."),"Funding Agreement",name))
    return out
def _budget_issues(name,project,agreement):
    if not name:return []
    out=[];doc=frappe.get_doc("Budget Line",name)
    if doc.get("is_group"):out.append(_issue("BUDGET_LINE_GROUP",_("Budget Line must be a leaf line."),"Budget Line",name))
    linked=_value(doc,("project",))
    if linked and project and linked!=project:out.append(_issue("BUDGET_PROJECT",_("Budget Line is not linked to the selected Project."),"Budget Line",name))
    linked_agreement=_value(doc,("funding_agreement",))
    if (linked_agreement or None)!=(agreement or None):out.append(_issue("BUDGET_AGREEMENT",_("Budget Line is not linked to the selected Funding Agreement."),"Budget Line",name))
    status=_value(doc,("status","approval_status"))
    if status != "Approved":out.append(_issue("BUDGET_NOT_APPROVED",_("Budget Line is not approved for allocation."),"Budget Line",name))
    return out
def validate_destination_details(destination,on_date,company=None,amount=None):
    project=destination.get("project");agreement=destination.get("funding_agreement");line=destination.get("budget_line")
    issues=_project_issues(project,on_date,company)+_agreement_issues(agreement,project,on_date,company)+_budget_issues(line,project,agreement)
    return issues
def validate_destination(destination,on_date,company=None,amount=None):return [x["message"] for x in validate_destination_details(destination,on_date,company,amount)]
def available_budget(budget_line, exclude_run=None, posting_date=None, *, reference_doctype="Payroll Allocation Run", transaction_type="Commitment", exclude_shared_run=None):
    if not budget_line:
        return None
    from qorg.qorg.finance_period_control.service import get_control_policy, resolve_budget_period
    from qorg.qorg.finance_period_control.policy_v2 import check_period_flags
    from qorg.qorg.finance_period_control.currency_basis import line_rate, period_allocation_base
    from qorg.qorg.finance_period_control.actuals import actual_for_line
    from qorg.qorg.finance_period_control.period_balances import open_commitment_for_period
    from qorg.qorg.finance_budget_grants.commitments import get_open_commitments
    doc = frappe.get_doc("Budget Line", budget_line)
    company = frappe.db.get_value("Project", doc.project, "company")
    currency = frappe.get_cached_value("Company", company, "default_currency")
    date = posting_date or frappe.utils.today()
    policy = get_control_policy(company, doc.project)
    if policy != "Disabled":
        period = resolve_budget_period(company,date,doc.project,require_open=True,reference_doctype=reference_doctype,transaction_type=transaction_type)[0]
        check_period_flags(period,transaction_type)
        approved=period_allocation_base(doc,period.name,currency)
        actual=actual_for_line(company,budget_line,period.from_date,period.to_date)
        committed=open_commitment_for_period(budget_line,period.name,company)
        period_name=period.name
    else:
        approved=flt(doc.line_cost)*line_rate(doc,currency)
        actual=actual_for_line(company,budget_line,"1900-01-01","9999-12-31")
        committed=get_open_commitments(project=doc.project,budget_line=budget_line,company=company,currency=currency).get("open_commitment",0)
        period_name=None
    from qorg.qorg.shared_cost_allocation.forecast import pending_shared_cost
    shared=pending_shared_cost(company,budget_line,period.from_date if period_name else None,
                               period.to_date if period_name else None,exclude_run=exclude_shared_run)
    # All figures are company currency; payroll commitments are already included.
    return {"source":"Commitment Ledger","approved":approved,"actual":actual,"other_commitments":committed,
            "payroll_reserved":None,"pending_shared_costs":shared,"available":approved-actual-committed-shared,"period":period_name,"policy":policy}

def eligible_amount(amount,rule,precision):
    eligible,_=eligible_split(amount,rule.eligible_percentage if rule.eligible_percentage is not None else 100,rule.maximum_eligible_amount,precision);return float(eligible)
