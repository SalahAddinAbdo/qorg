from __future__ import annotations

from collections import defaultdict
import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate


def advance_options(travel_request):
    request=frappe.get_doc("Travel Request",travel_request)
    totals=defaultdict(float)
    for row in request.qorg_funding or []:
        if row.settlement_method=="Employee Advance" and row.payment_responsibility=="Employee":
            totals[row.currency]+=flt(row.amount)
    existing=frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},fields=["currency","advance_amount"])
    for row in existing:totals[row.currency]-=flt(row.advance_amount)
    return [{"currency":currency,"amount":flt(amount,2)} for currency,amount in sorted(totals.items()) if amount>0.01]


def claim_options(travel_request):
    request=frappe.get_doc("Travel Request",travel_request);totals=defaultdict(float)
    for row in request.costings or []:
        if flt(row.qorg_approved_amount)>0:totals[row.qorg_currency]+=flt(row.qorg_approved_amount)
    existing=frappe.get_all("Expense Claim",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},pluck="currency")
    return [{"currency":currency,"approved_amount":flt(amount,2),"exists":currency in existing} for currency,amount in sorted(totals.items())]


def make_advance(request,currency):
    options={row["currency"]:row["amount"] for row in advance_options(request.name)}
    amount=flt(options.get(currency))
    if not amount:frappe.throw(_("No remaining advance-eligible amount exists in currency {0}.").format(currency))
    existing=frappe.db.exists("Employee Advance",{"qorg_travel_request":request.name,"currency":currency,"docstatus":["<",2]})
    if existing:return frappe.get_doc("Employee Advance",existing)
    company_currency=frappe.get_cached_value("Company",request.company,"default_currency")
    exchange_rate=1 if currency==company_currency else _funding_exchange_rate(request,currency,"Employee Advance")
    advance=frappe.get_doc({"doctype":"Employee Advance","employee":request.employee,"company":request.company,"posting_date":nowdate(),
        "purpose":_("Travel advance for {0}").format(request.name),"advance_amount":amount,"currency":currency,"exchange_rate":exchange_rate,
        "qorg_travel_request":request.name,"qorg_project":request.qorg_project,"qorg_cost_center":request.get("cost_center"),
        "qorg_budget_line":request.qorg_budget_line,"qorg_funding_agreement":request.qorg_funding_agreement,
        "qorg_exchange_date":nowdate(),"qorg_exchange_reference":_("Travel funding allocation")})
    advance.insert();return advance


def make_claim(request,currency,report=None):
    existing=frappe.db.exists("Expense Claim",{"qorg_travel_request":request.name,"currency":currency,"docstatus":["<",2]})
    if existing:return frappe.get_doc("Expense Claim",existing)
    company_currency=frappe.get_cached_value("Company",request.company,"default_currency")
    exchange_rate=1 if currency==company_currency else _cost_exchange_rate(request,currency)
    claim=frappe.get_doc({"doctype":"Expense Claim","employee":request.employee,"company":request.company,"posting_date":nowdate(),
        "currency":currency,"exchange_rate":exchange_rate,"project":request.qorg_project,"cost_center":request.get("cost_center"),
        "qorg_travel_request":request.name,"qorg_travel_report":report,"qorg_cost_center":request.get("cost_center"),
        "qorg_budget_line":request.qorg_budget_line,"qorg_funding_agreement":request.qorg_funding_agreement,
        "remark":_("Travel expenses for {0}").format(request.name)})
    for row in request.costings or []:
        if row.qorg_currency!=currency or not flt(row.qorg_approved_amount):continue
        claim.append("expenses",{"expense_date":getdate(request.qorg_actual_return or nowdate()),"expense_type":row.expense_type,
            "description":row.comments or row.description,"amount":row.qorg_requested_amount,"sanctioned_amount":row.qorg_approved_amount,
            "cost_center":row.qorg_cost_center or request.get("cost_center"),"project":row.qorg_project or request.qorg_project,
            "qorg_budget_line":row.qorg_budget_line or request.qorg_budget_line,"qorg_funding_agreement":row.qorg_funding_agreement or request.qorg_funding_agreement})
    if not claim.expenses:frappe.throw(_("No approved travel cost rows exist in currency {0}.").format(currency))
    _append_travel_advances(claim,request.name,currency)
    claim.insert()
    from qorg.qorg.employee_mobility.cost_distribution import sync_claim
    sync_claim(claim,request)
    claim.save()
    return claim


def _append_travel_advances(claim,travel_request,currency):
    from hrms.hr.doctype.expense_claim.expense_claim import get_expense_claim_advances
    advances=frappe.get_all("Employee Advance",filters={"qorg_travel_request":travel_request,"employee":claim.employee,"company":claim.company,
        "currency":currency,"docstatus":1,"paid_amount":[">",0]},pluck="name")
    available=[]
    for name in advances:
        holder=frappe.new_doc("Expense Claim");holder.employee=claim.employee;holder.company=claim.company;holder.currency=currency
        get_expense_claim_advances(holder,frappe.get_doc("Employee Advance",name));available.extend(holder.advances or [])
    remaining=sum(flt(row.sanctioned_amount) for row in claim.expenses)
    for row in available:
        if remaining<=0:break
        amount=min(flt(row.unclaimed_amount),remaining)
        if amount<=0:continue
        values=row.as_dict();values.pop("name",None);values["allocated_amount"]=amount;values["base_allocated_amount"]=flt(amount)*flt(row.exchange_rate or 1)
        claim.append("advances",values);remaining-=amount


def settlement(travel_request):
    request=frappe.get_doc("Travel Request",travel_request)
    advances=frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},fields=["name","advance_amount","paid_amount","claimed_amount","return_amount","currency"])
    claims=frappe.get_all("Expense Claim",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},fields=["name","docstatus","base_total_sanctioned_amount","base_total_advance_amount","base_total_amount_reimbursed","currency"])
    paid_base=0
    for row in advances:
        paid_base+=_to_base(request,row.currency,flt(row.paid_amount),"Employee Advance")
    claimed_base=sum(flt(row.base_total_sanctioned_amount) for row in claims if row.docstatus==1)
    allocated_base=sum(flt(row.base_total_advance_amount) for row in claims if row.docstatus==1)
    reimbursed_base=sum(flt(row.base_total_amount_reimbursed) for row in claims if row.docstatus==1)
    direct=0
    for row in request.qorg_funding or []:
        if row.employee_settlement_relevant and (row.payment_responsibility=="Organization" or row.settlement_method=="Direct Payment"):
            direct+=flt(row.base_amount)
    payable=max(0,claimed_base-allocated_base-direct-reimbursed_base)
    recoverable=max(0,allocated_base+direct-claimed_base)
    status=_status(advances,claims,payable,recoverable,paid_base)
    values={"qorg_advance_paid":flt(paid_base,2),"qorg_claimed_total":flt(claimed_base,2),"qorg_payable_total":flt(payable,2),
        "qorg_recoverable_total":flt(recoverable,2),"qorg_settlement_status":status}
    frappe.db.set_value(request.doctype,request.name,values,update_modified=True)
    for report in frappe.get_all("Travel Report",filters={"travel_request":request.name,"docstatus":["<",2]},pluck="name"):
        frappe.get_doc("Travel Report",report).refresh_financials(save=True)
    return values


def payment_entry(reference_doctype,reference_name,purpose,travel_request,travel_report=None,party_amount=None):
    from hrms.overrides.employee_payment_entry import get_payment_entry_for_employee
    doc=frappe.get_doc(reference_doctype,reference_name);doc.check_permission("read")
    payment=get_payment_entry_for_employee(reference_doctype,reference_name,party_amount=party_amount)
    payment.qorg_travel_request=travel_request;payment.qorg_travel_report=travel_report;payment.qorg_payment_purpose=purpose
    return payment


def _status(advances,claims,payable,recoverable,paid):
    if recoverable>0.01:return "Employee Recoverable"
    if payable>0.01:return "Employee Payable"
    if claims and all(row.docstatus==1 for row in claims) and (paid or not advances):return "Settled"
    if claims:return "Partially Settled"
    if paid:return "Advance Paid"
    if advances:return "Advance Pending"
    return "Not Started"

def _to_base(request,currency,amount,method):return flt(amount)*flt(_funding_exchange_rate(request,currency,method))
def _funding_exchange_rate(request,currency,method):
    rates=[flt(row.exchange_rate) for row in request.qorg_funding or [] if row.currency==currency and row.settlement_method==method and flt(row.exchange_rate)>0]
    if not rates:frappe.throw(_("No exchange rate is configured for {0} funding in currency {1}.").format(method,currency))
    if max(rates)-min(rates)>0.000001:frappe.throw(_("Funding rows in currency {0} use different exchange rates; create separate advances or align the rates.").format(currency))
    return rates[0]
def _cost_exchange_rate(request,currency):
    rates=[flt(row.qorg_exchange_rate) for row in request.costings or [] if row.qorg_currency==currency and flt(row.qorg_exchange_rate)>0]
    if not rates:return 1
    if max(rates)-min(rates)>0.000001:frappe.throw(_("Cost rows in currency {0} use different exchange rates; align them before creating one Expense Claim.").format(currency))
    return rates[0]
