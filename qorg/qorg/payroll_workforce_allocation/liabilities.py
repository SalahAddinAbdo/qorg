import json,frappe
from frappe import _
from frappe.utils import flt,getdate
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting

def liability_policy(company):
    meta=frappe.get_meta("Company")
    return get_company_effective_setting("payroll_liability_allocation_policy", company, default="Do Not Split")
def _effective(rule,on_date):return (not rule.effective_from or getdate(rule.effective_from)<=getdate(on_date)) and (not rule.effective_to or getdate(rule.effective_to)>=getdate(on_date))
def resolve_liability_rules(run):
    mode=liability_policy(run.company);rules=[]
    if mode=="Do Not Split":return rules
    policies={x.policy_reference for x in run.result_rows if x.policy_reference}
    for name in policies:
        policy=frappe.get_doc("Payroll Cost Policy",name)
        for row in policy.liability_rules:
            if not row.enable_dimension_split or not row.liability_account or not _effective(row,run.end_date):continue
            if mode=="Split Statutory Liabilities" and not row.get("is_statutory"):continue
            if mode=="Split Selected Liabilities" and not row.enable_dimension_split:continue
            rules.append(row)
    return sorted(rules,key=lambda x:(x.get("priority") or 10,x.idx))
def effective_liability_rules(run):
    rules=[];seen=set()
    policies={x.policy_reference for x in run.result_rows if x.policy_reference}
    for name in policies:
        for row in frappe.get_doc("Payroll Cost Policy",name).liability_rules:
            key=(row.salary_component,row.liability_account,row.party_type,row.party)
            if row.liability_account and _effective(row,run.end_date) and key not in seen:
                rules.append(row);seen.add(key)
    return sorted(rules,key=lambda x:(x.get("priority") or 10,x.idx))

def should_split_liability(mode,rule):
    if mode=="Do Not Split":return False
    if mode=="Split Statutory Liabilities":return bool(rule.get("is_statutory"))
    if mode=="Split Selected Liabilities":return bool(rule.enable_dimension_split)
    return mode=="Split All Payroll Liabilities"
def resolve_liability_basis(run,rule):
    rows=[x for x in run.result_rows if not rule.source_salary_component or x.salary_component==rule.source_salary_component]
    if rule.allocation_basis=="Taxable Earnings Allocation": rows=[x for x in rows if x.component_category=="Allocable Earning"]
    elif rule.allocation_basis=="Net Pay Allocation": rows=[x for x in rows if x.component_category in ("Allocable Earning","Employee Deduction")]
    total=sum(abs(flt(x.company_currency_amount or x.allocated_amount)) for x in rows)
    return [(x,abs(flt(x.company_currency_amount or x.allocated_amount))/total if total else 0) for x in rows]
def build_liability_dimensions(result,rule):
    dims={}
    if rule.copy_project and result.project:dims["project"]=result.project
    if rule.copy_cost_center and result.cost_center:dims["cost_center"]=result.cost_center
    if rule.copy_funding_dimensions:
        if result.funding_agreement:dims["funding_agreement"]=result.funding_agreement
        if result.budget_line:dims["budget_line"]=result.budget_line
        try:dims.update(json.loads(result.dimension_snapshot or "{}"))
        except Exception:pass
    return dims
def liability_accounts_for_company(company):
    accounts=set()
    for name in frappe.get_all("Payroll Cost Policy",filters={"company":company,"docstatus":1},pluck="name",limit_page_length=0):
        for row in frappe.get_doc("Payroll Cost Policy",name).liability_rules:
            if row.liability_account:accounts.add(row.liability_account)
    return accounts
def payment_liability_rows(doc):return [x for x in (doc.references or []) if x.reference_doctype=="Journal Entry"] if hasattr(doc,"references") else []
def validate_payment_dimensions(doc,method=None):
    if not get_company_effective_setting("enforce_liability_dimensions_on_payment", doc.company, default=1):
        return []
    accounts=liability_accounts_for_company(doc.company);issues=[]
    if not accounts:return issues
    gl_accounts={x.account for x in getattr(doc,"accounts",[]) if x.account in accounts}
    if not gl_accounts:
        for field in ("paid_from","paid_to"):
            if doc.get(field) in accounts:gl_accounts.add(doc.get(field))
    if not gl_accounts:return issues
    required=[]
    for name in frappe.get_all("Payroll Cost Policy",filters={"company":doc.company,"docstatus":1},pluck="name",limit_page_length=0):
        required.extend(x for x in frappe.get_doc("Payroll Cost Policy",name).liability_rules if x.liability_account in gl_accounts and x.require_dimensions_on_payment)
    for rule in required:
        for field,enabled in (("project",rule.copy_project),("cost_center",rule.copy_cost_center),("funding_agreement",rule.copy_funding_dimensions),("budget_line",rule.copy_funding_dimensions)):
            if enabled and doc.meta.has_field(field) and not doc.get(field):issues.append(_("{0} is required for payroll liability payment account {1}.").format(field,rule.liability_account))
    if issues:frappe.throw("<br>".join(issues))
    return issues
def _payment_status(accrued,paid,reversed=0):
    net_paid=flt(paid);outstanding=flt(accrued-net_paid)
    if abs(accrued)<0.01 and abs(net_paid)<0.01:return "Paid",net_paid,outstanding
    if reversed and abs(net_paid)<0.01:return "Reversed",net_paid,outstanding
    if net_paid<0.01:return "Pending",net_paid,outstanding
    if outstanding>0.01:return "Partly Paid",net_paid,outstanding
    if outstanding<-0.01:return "Overpaid",net_paid,outstanding
    return "Paid",net_paid,outstanding

def reconcile_liability_payment(run):
    rules=effective_liability_rules(run);details=[];total_accrued=total_paid=total_reversed=0
    if not run.journal_entry or not rules:
        return {"accrued":0,"paid":0,"reversed":0,"outstanding":0,"status":"Pending","details":[],"payment_entries":[]}
    if frappe.db.exists("DocType", "Payment Entry Reference"):
        payment_refs=frappe.get_all("Payment Entry Reference",filters={"reference_doctype":"Journal Entry","reference_name":["in",list({run.journal_entry,run.source_accrual_journal_entry} - {None,""})],"docstatus":["in",[1,2]]},fields=["parent","docstatus"],limit_page_length=0)
    else:
        payment_refs=[]
    payments=sorted({x.parent for x in payment_refs})
    payments=[name for name in payments if frappe.db.count("Payment Entry Reference",{"parent":name})==1]
    cancelled_payments={x.parent for x in payment_refs if x.docstatus==2}
    active_payments={x.parent for x in payment_refs if x.docstatus==1}
    payment_meta=frappe.get_meta("GL Entry")
    has_party=payment_meta.has_field("party") and payment_meta.has_field("party_type")
    for rule in rules:
        filters={"voucher_type":"Journal Entry","voucher_no":run.journal_entry,"account":rule.liability_account,"is_cancelled":0}
        if has_party and rule.party_type:filters["party_type"]=rule.party_type
        if has_party and rule.party:filters["party"]=rule.party
        accrued=flt(frappe.db.sql("select coalesce(sum(credit-debit),0) from `tabGL Entry` where voucher_type='Journal Entry' and voucher_no=%s and account=%s and is_cancelled=0"+(" and party_type=%s" if rule.party_type else "")+(" and party=%s" if rule.party else ""),tuple([run.source_accrual_journal_entry or run.journal_entry,rule.liability_account]+([rule.party_type] if rule.party_type else [])+([rule.party] if rule.party else [])))[0][0])
        paid=reversed=0;last_date=None;used=[]
        if payments:
            gl_filters={"voucher_type":"Payment Entry","voucher_no":["in",payments],"account":rule.liability_account}
            fields=["voucher_no","posting_date","debit","credit","is_cancelled"]
            if has_party:fields += ["party_type","party"]
            for row in frappe.get_all("GL Entry",filters=gl_filters,fields=fields,limit_page_length=0):
                if has_party and rule.party_type and row.party_type!=rule.party_type:continue
                if has_party and rule.party and row.party!=rule.party:continue
                amount=flt(row.debit-row.credit)
                if row.is_cancelled or row.voucher_no in cancelled_payments:reversed+=max(amount,0)
                elif row.voucher_no in active_payments:paid+=amount
                last_date=max(filter(None,[last_date,row.posting_date])) if last_date else row.posting_date
                used.append(row.voucher_no)
        status,net_paid,outstanding=_payment_status(accrued,paid,reversed)
        details.append({"salary_component":rule.salary_component,"account":rule.liability_account,"party_type":rule.party_type,"party":rule.party,"expected_amount":accrued,"paid_amount":net_paid,"outstanding_amount":outstanding,"payment_status":status,"payment_date":last_date,"payment_entries":sorted(set(used)),"reversal_reference":next((x for x in used if x in cancelled_payments),None)})
        total_accrued+=accrued;total_paid+=paid;total_reversed+=reversed
    status,net_paid,outstanding=_payment_status(total_accrued,total_paid,total_reversed)
    if details and any(x["payment_status"]!="Paid" for x in details) and status=="Paid":status="Partly Paid"
    return {"accrued":total_accrued,"paid":net_paid,"reversed":total_reversed,"outstanding":outstanding,"status":status,"details":details,"accounts":sorted({x.liability_account for x in rules}),"payment_entries":payments}
def validate_liability_configuration(run):
    mode=liability_policy(run.company)
    if mode=="Do Not Split":return []
    rules=resolve_liability_rules(run);return [] if rules else [_('No effective Payroll Liability Rule is available for the selected liability allocation mode.')]
