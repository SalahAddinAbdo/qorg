import json,frappe
from frappe import _
from frappe.utils import flt
from .dimensions import apply_dimensions
from .liabilities import resolve_liability_rules,resolve_liability_basis,build_liability_dimensions
from .accounting_trace import group_allocation_rows
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting

PAYROLL_SETTING_MAP={
    "custom_payroll_allocation_clearing_account":"payroll_allocation_clearing_account",
    "custom_payroll_allocation_rounding_account":"payroll_allocation_rounding_account",
}
def _company_value(company,field):
    return get_company_effective_setting(PAYROLL_SETTING_MAP.get(field,field), company)
def component_account(component,company):return frappe.db.get_value("Salary Component Account",{"parent":component,"company":company},"account") if frappe.db.exists("DocType","Salary Component Account") else None
def payroll_accrual_journal(run):
    pe=frappe.get_doc("Payroll Entry",run.payroll_entry)
    candidates=set()
    for field in ("journal_entry","accrual_jv","salary_slip_journal_entry"):
        if pe.meta.has_field(field) and pe.get(field):candidates.add(pe.get(field))
    if frappe.get_meta("Salary Slip").has_field("journal_entry"):
        candidates.update(x for x in frappe.get_all("Salary Slip",filters={"payroll_entry":pe.name,"docstatus":1},pluck="journal_entry") if x)
    if not candidates and frappe.get_meta("Journal Entry").has_field("payroll_entry"):
        # Bank/Cash entries are settlement, not salary accrual.
        candidates.update(frappe.get_all("Journal Entry",filters={"payroll_entry":pe.name,"docstatus":1,"voucher_type":"Journal Entry"},pluck="name"))
    if len(candidates)!=1:return None
    name=next(iter(candidates))
    journal=frappe.get_doc("Journal Entry",name)
    if journal.docstatus!=1 or journal.company!=run.company or journal.voucher_type!="Journal Entry":
        return None
    return name

def _dimensions(row):
    out={"project":row.project,"cost_center":row.cost_center,"funding_agreement":row.funding_agreement,"budget_line":row.budget_line}
    try:out.update(json.loads(row.dimension_snapshot or "{}"))
    except Exception:pass
    return {k:v for k,v in out.items() if v}
def _append(je,account,debit,credit,dimensions,ref=None,party_type=None,party=None,remarks=None):
    account_currency=frappe.db.get_value("Account",account,"account_currency")
    if account_currency!=frappe.get_cached_value("Company",je.company,"default_currency"):
        frappe.throw(_("Payroll reclassification requires company-currency GL accounts. Review account {0}.").format(account))
    values={"account":account,"debit_in_account_currency":flt(debit),"credit_in_account_currency":flt(credit)}
    if party_type: values["party_type"]=party_type
    if party: values["party"]=party
    row=je.append("accounts",values)
    apply_dimensions(row,dimensions or {})
    if ref and row.meta.has_field("reference_type"):row.reference_type="Payroll Entry";row.reference_name=ref
    if remarks and row.meta.has_field("user_remark"):row.user_remark=remarks
    return row

def _posting_preferences(run):
    names=sorted({x.policy_reference for x in run.result_rows if x.policy_reference})
    policies=[frappe.get_doc("Payroll Cost Policy",name) for name in names]
    rank={"Account and Dimensions":0,"Salary Component":1,"Employee":2,"Employee and Salary Component":3}
    levels=[x.journal_entry_detail_level or "Salary Component" for x in policies]
    level=max(levels,key=lambda x:rank.get(x,1)) if levels else "Salary Component"
    limits=[int(x.maximum_journal_entry_rows or 2000) for x in policies]
    return level,min(limits) if limits else 2000

def _group_remarks(group,detail_level):
    parts=[group.get("posting_role")]
    if detail_level in ("Salary Component","Employee and Salary Component") and group.get("salary_component"):parts.append(group["salary_component"])
    if detail_level in ("Employee","Employee and Salary Component") and group.get("employee"):parts.append(group["employee"])
    if detail_level in ("Employee","Employee and Salary Component") and group.get("salary_slip"):parts.append(group["salary_slip"])
    return " | ".join(str(x) for x in parts if x)

def _persist_trace(je,trace):
    for account_row,source_rows in trace:
        for result in source_rows:
            if not getattr(result,"name",None):continue
            frappe.db.set_value("Payroll Allocation Result",result.name,{"journal_entry":je.name,"journal_entry_account_row":account_row.name},update_modified=False)
def _assert_balanced(je):
    d=sum(flt(x.debit_in_account_currency) for x in je.accounts);c=sum(flt(x.credit_in_account_currency) for x in je.accounts);difference=flt(d-c,2)
    if abs(difference)>0 and abs(difference)<=0.05:
        account=_company_value(je.company,"custom_payroll_allocation_rounding_account")
        if account:_append(je,account,0 if difference>0 else abs(difference),difference if difference>0 else 0,{"cost_center":_company_value(je.company,"cost_center")});d=sum(flt(x.debit_in_account_currency) for x in je.accounts);c=sum(flt(x.credit_in_account_currency) for x in je.accounts)
    if abs(d-c)>0.005:frappe.throw(_("Payroll reclassification Journal Entry is not balanced. Debit {0}, Credit {1}. Configure a Payroll Allocation Rounding Account for small currency differences.").format(d,c))
def _accrual_gl(accrual):
    # Reads submitted rows from tabGL Entry through the Frappe ORM.
    fields=["account","debit","credit","project","cost_center","account_currency","party_type","party"]
    meta=frappe.get_meta("GL Entry")
    from .dimensions import active_dimensions
    for f in ("funding_agreement","budget_line",*(d.fieldname for d in active_dimensions())):
        if f not in fields and meta.has_field(f):fields.append(f)
    return frappe.get_all("GL Entry",filters={"voucher_type":"Journal Entry","voucher_no":accrual,"is_cancelled":0},fields=fields,limit_page_length=0)
def _source_rows(gl,account,debit=True):return [x for x in gl if x.account==account and (flt(x.debit)>0 if debit else flt(x.credit)>0)]
def _source_dims(row):
    from .dimensions import active_dimensions
    return {k:row.get(k) for k in ("project","cost_center","funding_agreement","budget_line",*(d.fieldname for d in active_dimensions())) if row.get(k)}
def _assert_clearing_funded(run,clearing_account,required_amount):
    accrual=payroll_accrual_journal(run)
    if not accrual:frappe.throw(_("No submitted Payroll accrual Journal Entry is linked to Payroll Entry {0}.").format(run.payroll_entry))
    funded=sum(flt(x.debit-x.credit) for x in _accrual_gl(accrual) if x.account==clearing_account)
    if funded+0.005<flt(required_amount):frappe.throw(_("Payroll accrual does not fund the clearing account sufficiently."))
    return accrual
def _posting_mode(run,gl,clearing,total):
    funded=sum(flt(x.debit-x.credit) for x in gl if x.account==clearing)
    return "Clearing Funded" if clearing and funded+0.005>=total else "Source Account Reclassification"
def _expense_rows(je,run,gl,mode,clearing,detail_level):
    by_source={};total=0;trace=[]
    def resolve_account(result):
        account=component_account(result.salary_component,run.company)
        if not account:frappe.throw(_("No component account is configured for Salary Component {0}.").format(result.salary_component))
        if result.source_account!=account:frappe.throw(_("Payroll component account changed after calculation. Recalculate or amend the run."))
        return account
    groups=group_allocation_rows(run.result_rows,resolve_account,detail_level)
    for group in groups:
        account=group["account"]
        if not account:frappe.throw(_("No target account is available for a payroll allocation group."))
        amount=flt(group["amount"])
        account_row=_append(je,account,amount,0,group["dimensions"],run.payroll_entry,group.get("party_type"),group.get("party"),_group_remarks(group,detail_level))
        trace.append((account_row,group["source_rows"]))
        source_account=group["source_account"]
        by_source[source_account]=by_source.get(source_account,0)+amount;total+=amount
    if mode=="Clearing Funded":
        _append(je,clearing,0,total,{"cost_center":_company_value(run.company,"cost_center")},run.payroll_entry,remarks=_("Payroll reclassification source"));return trace
    for source_account,amount in by_source.items():
        source=_source_rows(gl,source_account,True);available=sum(flt(x.debit-x.credit) for x in gl if x.account==source_account)
        if available+0.005<amount:frappe.throw(_("Payroll accrual source account {0} does not contain enough debit to reclassify {1}.").format(source_account,amount))
        remaining=amount
        for row in source:
            part=min(remaining,flt(row.debit))
            if part:_append(je,source_account,0,part,_source_dims(row),run.payroll_entry,row.get("party_type"),row.get("party"),_("Payroll reclassification source"));remaining-=part
            if remaining<=0.005:break
    return trace
def _liability_rows(je,run,gl):
    seen=set()
    for rule in resolve_liability_rules(run):
        account=rule.liability_account
        if account in seen:frappe.throw(_("Multiple liability rules reference the same source account. Resolve the policy before posting."))
        seen.add(account)
        if any(r.account==account and flt(r.debit)>0 for r in gl):frappe.throw(_("Mixed debit and credit liability source requires manual review."))
        source=_source_rows(gl,account,False);total=sum(flt(x.credit-x.debit) for x in source)
        if total<=0:continue
        basis=resolve_liability_basis(run,rule)
        if not basis:frappe.throw(_("No allocation basis was resolved for liability account {0}.").format(account))
        # Remove the undimensioned/original liability and recreate it by approved dimensions.
        for row in source:_append(je,account,flt(row.credit-row.debit),0,_source_dims(row),run.payroll_entry,row.get("party_type"),row.get("party"),_("Liability source | {0}").format(rule.salary_component))
        assigned=0
        for idx,(result,share) in enumerate(basis):
            amount=total-assigned if idx==len(basis)-1 else flt(total*share,2);assigned+=amount
            _append(je,account,0,amount,build_liability_dimensions(result,rule),run.payroll_entry,rule.party_type,rule.party,_("Liability | {0}").format(rule.salary_component))
def create_reclassification_entry(run):
    if run.journal_entry:
        frappe.throw(_("A linked journal already exists. Review its status before posting."))
    existing=frappe.db.exists("Journal Entry",{"custom_payroll_allocation_run":run.name,"docstatus":["<",2]}) if frappe.get_meta("Journal Entry").has_field("custom_payroll_allocation_run") else None
    if existing:frappe.throw(_("An existing journal is linked to this allocation. Review it before posting."))
    accrual=payroll_accrual_journal(run)
    if not accrual:frappe.throw(_("No submitted Payroll accrual Journal Entry is linked to Payroll Entry {0}.").format(run.payroll_entry))
    gl=_accrual_gl(accrual);clearing=_company_value(run.company,"custom_payroll_allocation_clearing_account");total=sum(flt(x.company_currency_amount) for x in run.result_rows if x.get("included_in_gl",1));mode=_posting_mode(run,gl,clearing,total)
    je=frappe.new_doc("Journal Entry");je.company=run.company;je.posting_date=run.posting_date or run.end_date;je.voucher_type="Journal Entry";je.user_remark=_("Payroll workforce-cost reclassification for {0} ({1})").format(run.name,mode)
    if je.meta.has_field("custom_payroll_allocation_run"):je.custom_payroll_allocation_run=run.name
    if je.meta.has_field("payroll_entry"):je.payroll_entry=run.payroll_entry
    detail_level,row_limit=_posting_preferences(run)
    trace=_expense_rows(je,run,gl,mode,clearing,detail_level);_liability_rows(je,run,gl);_assert_balanced(je)
    if len(je.accounts)>row_limit:
        frappe.throw(_("The Journal Entry would contain {0} rows, exceeding the policy limit of {1}. Choose a less detailed Journal Entry Detail Level or increase the controlled limit.").format(len(je.accounts),row_limit))
    je.insert();je.submit();_persist_trace(je,trace);return je.name
def create_reversal_entry(run):
    if run.reversal_journal_entry and frappe.db.exists("Journal Entry",run.reversal_journal_entry):return run.reversal_journal_entry
    if not run.journal_entry:frappe.throw(_("No posted Journal Entry exists to reverse."))
    original=frappe.get_doc("Journal Entry",run.journal_entry)
    if original.docstatus!=1:frappe.throw(_("Only a submitted Journal Entry can be reversed."))
    reversal=frappe.new_doc("Journal Entry");reversal.company=original.company;reversal.posting_date=frappe.utils.today();reversal.voucher_type="Journal Entry";reversal.user_remark=_("Reversal of {0} for Payroll Allocation Run {1}").format(original.name,run.name)
    if reversal.meta.has_field("custom_payroll_allocation_run"):reversal.custom_payroll_allocation_run=run.name
    for source in original.accounts:
        values=source.as_dict(no_nulls=True)
        for key in ("name","parent","parentfield","parenttype","idx"):values.pop(key,None)
        values["debit_in_account_currency"],values["credit_in_account_currency"]=flt(source.credit_in_account_currency),flt(source.debit_in_account_currency);reversal.append("accounts",values)
    _assert_balanced(reversal);reversal.insert();reversal.submit();return reversal.name
