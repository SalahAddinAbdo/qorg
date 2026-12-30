from __future__ import annotations

from collections import defaultdict
from math import isfinite
import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate
from . import travel_state


def _request(name, permission="read", lock=False):
    request=frappe.get_doc("Travel Request",name)
    request.check_permission(permission)
    if lock:
        frappe.db.get_value("Travel Request",name,"name",for_update=True)
        request=frappe.get_doc("Travel Request",name);request.check_permission(permission)
    return request


def _advance_limits(request):
    totals=defaultdict(float)
    for row in request.qorg_funding or []:
        if row.settlement_method=="Employee Advance" and row.payment_responsibility=="Employee":
            totals[row.currency]+=flt(row.amount)
    # Apply the configured percentage cap in each currency to avoid mixing currencies.
    percent=frappe.db.get_single_value("Travel Settings","max_advance_percent")
    percent=100 if percent is None else flt(percent)
    return {currency:flt(amount*percent/100,2) for currency,amount in totals.items()}


def advance_options(travel_request):
    request=_request(travel_request)
    totals=_advance_limits(request)
    existing=frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},fields=["currency","advance_amount"])
    occupied={row.currency for row in existing}
    return [{"currency":currency,"amount":amount} for currency,amount in sorted(totals.items()) if currency not in occupied and amount>0.005]


def employee_costs(request):
    """Approved employee-reimbursable portion only, excluding planned direct payment."""
    direct=defaultdict(float)
    for funding in request.qorg_funding or []:
        if funding.payment_responsibility=="Organization" or funding.settlement_method=="Direct Payment":
            direct[funding.cost_row]+=flt(funding.base_amount)
    result=[]
    for row in request.costings or []:
        rate=flt(row.qorg_exchange_rate)
        if flt(row.qorg_approved_amount)<=0:continue
        if rate<=0 or not row.qorg_currency:frappe.throw(_("Travel cost requires a valid currency and exchange rate."))
        employee_base=max(0,flt(row.qorg_approved_amount)*rate-direct[row.name])
        amount=flt(employee_base/rate,2)
        if amount>0.005:result.append((row,amount))
    return result


def claim_options(travel_request):
    request=_request(travel_request);totals=defaultdict(float)
    for row,amount in employee_costs(request):totals[row.qorg_currency]+=amount
    existing=frappe.get_all("Expense Claim",filters={"qorg_travel_request":request.name,"docstatus":["<",2],"status":["!=","Rejected"]},pluck="currency")
    return [{"currency":currency,"approved_amount":flt(amount,2),"exists":currency in existing} for currency,amount in sorted(totals.items())]


def _validate_report(request, report):
    if not report:return
    doc=frappe.get_doc("Travel Report",report);doc.check_permission("read")
    if doc.travel_request!=request.name or doc.employee!=request.employee or doc.company!=request.company or doc.docstatus==2:
        frappe.throw(_("Travel Report must belong to the same active travel request."))


def make_advance(request,currency):
    request=_request(request.name,lock=True)
    if not travel_state.can_depart(request):
        frappe.throw(_("Advance requires approved travel not yet returned."))
    existing=frappe.db.get_value("Employee Advance",{"qorg_travel_request":request.name,"currency":currency,"docstatus":["<",2]},"name",for_update=True)
    if existing:
        doc=frappe.get_doc("Employee Advance",existing);doc.check_permission("read");return doc
    amount=flt(_advance_limits(request).get(currency))
    if amount<=0:frappe.throw(_("No remaining advance-eligible amount exists in currency {0}.").format(currency))
    company_currency=frappe.get_cached_value("Company",request.company,"default_currency")
    if currency!=company_currency:
        _funding_exchange_rate(request,currency,"Employee Advance")
    advance=frappe.get_doc({"doctype":"Employee Advance","employee":request.employee,"company":request.company,"posting_date":nowdate(),
        "purpose":_("Travel advance for {0}").format(request.name),"advance_amount":amount,"currency":currency,
        "qorg_travel_request":request.name,"qorg_project":request.qorg_project,"qorg_cost_center":request.get("cost_center"),
        "qorg_budget_line":request.qorg_budget_line,"qorg_funding_agreement":request.qorg_funding_agreement,
        "qorg_exchange_date":nowdate(),"qorg_exchange_reference":_("Travel funding allocation")})
    advance.insert();return advance


def make_claim(request,currency,report=None):
    request=_request(request.name,lock=True)
    if not travel_state.can_claim(request):
        frappe.throw(_("Expense Claim requires returned, open travel."))
    _validate_report(request,report)
    existing=frappe.db.get_value("Expense Claim",{"qorg_travel_request":request.name,"currency":currency,"docstatus":["<",2],"status":["!=","Rejected"]},"name",for_update=True)
    if existing:
        doc=frappe.get_doc("Expense Claim",existing);doc.check_permission("read");return doc
    company_currency=frappe.get_cached_value("Company",request.company,"default_currency")
    exchange_rate=1 if currency==company_currency else _cost_exchange_rate(request,currency)
    claim=frappe.get_doc({"doctype":"Expense Claim","employee":request.employee,"company":request.company,"posting_date":nowdate(),
        "currency":currency,"exchange_rate":exchange_rate,"project":request.qorg_project,"cost_center":request.get("cost_center"),
        "qorg_travel_request":request.name,"qorg_travel_report":report,"qorg_cost_center":request.get("cost_center"),
        "qorg_budget_line":request.qorg_budget_line,"qorg_funding_agreement":request.qorg_funding_agreement,
        "remark":_("Travel expenses for {0}").format(request.name)})
    for row,amount in employee_costs(request):
        if row.qorg_currency!=currency:continue
        claim.append("expenses",{"expense_date":getdate(request.qorg_actual_return or nowdate()),"expense_type":row.expense_type,
            "description":row.comments or row.description,"amount":amount,"sanctioned_amount":amount,"qorg_travel_cost_row":row.name,
            "cost_center":row.qorg_cost_center or request.get("cost_center"),"project":row.qorg_project or request.qorg_project,
            "qorg_budget_line":row.qorg_budget_line or request.qorg_budget_line,"qorg_funding_agreement":row.qorg_funding_agreement or request.qorg_funding_agreement})
    if not claim.expenses:frappe.throw(_("No approved travel cost rows exist in currency {0}.").format(currency))
    _append_travel_advances(claim,request.name,currency)
    claim.insert()
    from qorg.qorg.employee_mobility.cost_distribution import sync_claim
    sync_claim(claim,request)
    claim.save()
    return claim


def _payment_rows(claim, name):
    from hrms.hr.doctype.expense_claim.expense_claim import get_expense_claim_advances

    holder = frappe.new_doc("Expense Claim")
    holder.employee, holder.company, holder.currency = claim.employee, claim.company, claim.currency
    get_expense_claim_advances(holder, frappe.get_doc("Employee Advance", name))
    rows = holder.advances or []
    # HRMS copies the advance-wide return onto every payment. Consume it once,
    # in the native oldest-payment order used for unreferenced adjustments.
    returned = flt(rows[0].return_amount) if rows else 0
    for row in rows:
        applied = min(max(flt(row.unclaimed_amount), 0), returned)
        row.return_amount = applied
        returned -= applied
    return rows


def validate_payment_allocations(claim):
    """Recheck submitted travel allocations against HRMS payment references."""
    by_advance = defaultdict(list)
    for row in claim.advances or []:
        if flt(row.allocated_amount) < 0:
            frappe.throw(_("Travel advance allocation cannot be negative."))
        if flt(row.allocated_amount):
            by_advance[row.employee_advance].append(row)
    for name in sorted(by_advance):
        frappe.db.get_value("Employee Advance", name, "name", for_update=True)
        available = {(r.reference_type, r.reference_name): r for r in _payment_rows(claim, name)}
        for row in by_advance[name]:
            source = available.pop((row.reference_type, row.reference_name), None)
            if (not source or source.advance_account != row.advance_account
                    or abs(flt(row.exchange_rate) - flt(source.exchange_rate)) > 0.000001
                    or flt(row.allocated_amount) > flt(source.unclaimed_amount) - flt(source.return_amount) + 0.000001):
                frappe.throw(_("Travel advance {0} has a duplicate, changed or insufficient payment. Refresh the advances.").format(name))


def _append_travel_advances(claim,travel_request,currency):
    advances=frappe.get_all("Employee Advance",filters={"qorg_travel_request":travel_request,"employee":claim.employee,"company":claim.company,
        "currency":currency,"docstatus":1,"paid_amount":[">",0]},pluck="name")
    available=[]
    for name in advances:
        available.extend(_payment_rows(claim,name))
    remaining=sum(flt(row.sanctioned_amount) for row in claim.expenses)
    for row in available:
        if remaining<=0:break
        amount=min(flt(row.unclaimed_amount)-flt(row.return_amount),remaining)
        if amount<=0:continue
        values=row.as_dict();values.pop("name",None);values["allocated_amount"]=amount;values["base_allocated_amount"]=flt(amount)*flt(claim.exchange_rate)
        claim.append("advances",values);remaining-=amount


def settlement_values(request):
    advances=frappe.get_all("Employee Advance",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},fields=["name","docstatus","status","advance_amount","paid_amount","claimed_amount","return_amount","currency","base_paid_amount","employee","company"])
    claim_meta=frappe.get_meta("Expense Claim")
    fields=["name","docstatus","status","approval_status","base_total_sanctioned_amount","total_amount_reimbursed","exchange_rate","currency","employee","company"]
    payable_field="base_grand_total" if claim_meta.has_field("base_grand_total") else "grand_total"
    fields.append(payable_field)

    claims=frappe.get_all("Expense Claim",filters={"qorg_travel_request":request.name,"docstatus":["<",2]},fields=fields)
    paid_base=claimed_base=payable=recoverable=0.0
    pending_advance=False
    for row in advances:
        if row.employee!=request.employee or row.company!=request.company:frappe.throw(_("Travel advance identity mismatch."))
        if row.docstatus==0:
            pending_advance=True;continue
        paid=flt(row.paid_amount)
        foreign=row.currency!=frappe.get_cached_value("Company",request.company,"default_currency")
        base_paid=flt(row.base_paid_amount) if foreign else paid
        if paid>0 and base_paid<=0:
            frappe.throw(_("The foreign advance has no posted base payment amount."))
        rate=base_paid/paid if paid else 1
        paid_base+=base_paid
        recoverable+=max(0,flt(row.paid_amount)-flt(row.claimed_amount)-flt(row.return_amount))*rate
        if row.status in ("Unpaid","Partially Paid") or paid+0.005<flt(row.advance_amount):pending_advance=True
    pending_claim=False
    successful_currencies=set()
    for row in claims:
        if row.employee!=request.employee or row.company!=request.company:frappe.throw(_("Travel claim identity mismatch."))
        if row.docstatus==0:
            pending_claim=True;continue
        if row.status=="Rejected" or row.approval_status=="Rejected":continue
        successful_currencies.add(row.currency)
        claimed_base+=flt(row.base_total_sanctioned_amount)
        # Grand Total is the native payable after advance adjustments; never deduct advances twice.
        if row.status!="Paid":
            if row.get(payable_field) is None:frappe.throw(_("Expense Claim grand total is missing."))
            rate=1 if row.currency==frappe.get_cached_value("Company",request.company,"default_currency") else flt(row.exchange_rate)
            if rate<=0:frappe.throw(_("Submitted Expense Claim has no valid exchange rate."))
            base_total=flt(row.get(payable_field))*(1 if payable_field=="base_grand_total" else rate)
            outstanding=max(0,base_total-flt(row.total_amount_reimbursed)*rate)
            payable+=outstanding
            if outstanding<=0.005:pending_claim=True
    expected={row.qorg_currency for row,amount in employee_costs(request)}
    missing_claims=bool(expected-successful_currencies)
    if request.qorg_returned and recoverable>0.005:status="Employee Recoverable"
    elif payable>0.005:status="Employee Payable"
    elif pending_advance:status="Advance Pending"
    elif request.qorg_returned and pending_claim or request.qorg_returned and missing_claims:status="Partially Settled"
    elif request.qorg_returned:status="Settled"
    elif paid_base:status="Advance Paid"
    else:status="Not Started"
    return {"qorg_advance_paid":flt(paid_base,2),"qorg_claimed_total":flt(claimed_base,2),"qorg_payable_total":flt(payable,2),
        "qorg_recoverable_total":flt(recoverable,2),"qorg_settlement_status":status}


def settlement(travel_request):
    request=_request(travel_request,"write",lock=True)
    return _store_settlement(request)


def _store_settlement(request):
    values=settlement_values(request)
    previous = request.get("qorg_settlement_status")
    frappe.db.set_value(request.doctype,request.name,values,update_modified=True)
    from .notification_dispatch import queue_settlement_notice
    queue_settlement_notice(request, previous, values["qorg_settlement_status"])
    for report in frappe.get_all("Travel Report",filters={"travel_request":request.name,"docstatus":["<",2]},pluck="name"):
        frappe.get_doc("Travel Report",report).refresh_financials(save=True)
    return values


def payment_capacity(doc):
    """Read the native outstanding amount in the employee party account currency."""
    from erpnext.accounts.utils import get_account_currency
    from hrms.overrides.employee_payment_entry import (
        get_grand_total_and_outstanding_amount, get_party_account,
    )
    account = get_party_account(doc)
    if not account:
        frappe.throw(_("{0} is required.").format(_("Payment Account")))
    total, outstanding = get_grand_total_and_outstanding_amount(
        doc, None, get_account_currency(account)
    )
    return flt(total), flt(outstanding)


def validate_payment_amount(amount, outstanding, precision):
    amount, outstanding = flt(amount, precision), flt(outstanding, precision)
    if not isfinite(amount) or amount <= 0:
        frappe.throw(_("Payment amount must be greater than 0."))
    if not isfinite(outstanding) or amount > outstanding:
        frappe.throw(_("Amount Exceeds Available Balance") + ": " + _("Outstanding Amount") + f": {outstanding}")
    return amount


def payment_entry(reference_doctype,reference_name,purpose,travel_request,travel_report=None,party_amount=None):
    from hrms.overrides.employee_payment_entry import get_payment_entry_for_employee
    request=_request(travel_request)
    expected_purpose={"Employee Advance":"Advance Payment","Expense Claim":"Claim Reimbursement"}
    if reference_doctype not in expected_purpose or purpose!=expected_purpose[reference_doctype]:
        frappe.throw(_("Unsupported payment purpose. Use the native Return action for advance returns."))
    doc=frappe.get_doc(reference_doctype,reference_name);doc.check_permission("read")
    if doc.docstatus!=1 or doc.get("qorg_travel_request")!=request.name or doc.company!=request.company or doc.employee!=request.employee:
        frappe.throw(_("Payment source must be a submitted document for this employee and travel."))
    _validate_report(request,travel_report)
    if not travel_state.is_open_submitted(request):frappe.throw(_("Payment requires an open, submitted travel request."))
    if not frappe.has_permission("Payment Entry","create"):frappe.throw(_("Payment Entry create permission is required."),frappe.PermissionError)
    total, outstanding = payment_capacity(doc)
    precision = frappe.get_precision("Payment Entry Reference", "allocated_amount")
    amount = validate_payment_amount(outstanding if party_amount is None else party_amount, outstanding, precision)
    payment=get_payment_entry_for_employee(reference_doctype,reference_name,party_amount=amount)
    # Native partial-payment mapping can seed total/outstanding with party_amount.
    # Keep the actual source balance visible without changing native allocation.
    for row in payment.references:
        if row.reference_doctype == reference_doctype and row.reference_name == reference_name:
            row.total_amount = total
            row.outstanding_amount = outstanding
    payment.qorg_travel_request=travel_request;payment.qorg_travel_report=travel_report;payment.qorg_payment_purpose=purpose
    return payment

def _funding_exchange_rate(request,currency,method):
    rates=[flt(row.exchange_rate) for row in request.qorg_funding or [] if row.currency==currency and row.settlement_method==method and flt(row.exchange_rate)>0]
    if not rates:frappe.throw(_("No exchange rate is configured for {0} funding in currency {1}.").format(method,currency))
    if max(rates)-min(rates)>0.000001:frappe.throw(_("Funding rows in currency {0} use different exchange rates; create separate advances or align the rates.").format(currency))
    return rates[0]
def _cost_exchange_rate(request,currency):
    rates=[flt(row.qorg_exchange_rate) for row in request.costings or [] if row.qorg_currency==currency and flt(row.qorg_exchange_rate)>0]
    if not rates:frappe.throw(_("No exchange rate is configured for this claim currency."))
    if max(rates)-min(rates)>0.000001:frappe.throw(_("Cost rows in currency {0} use different exchange rates; align them before creating one Expense Claim.").format(currency))
    return rates[0]

def refresh_linked_settlements(doc,method=None):
    """Read final HRMS balances after all native submit/cancel handlers."""
    from .travel_workflow import linked_travel_names
    names=linked_travel_names(doc)
    if not names:
        return
    key="qorg_pending_travel_settlements"
    pending=getattr(frappe.local,key,None)
    if pending is None:
        pending=set()
        setattr(frappe.local,key,pending)
        def flush():
            setattr(frappe.local,key,None)
            for name in sorted(pending):
                request=frappe.get_doc("Travel Request",name,for_update=True)
                if travel_state.is_open_submitted(request):
                    _store_settlement(request)
        frappe.db.before_commit.add(flush)
        frappe.db.after_rollback.add(lambda:setattr(frappe.local,key,None))
    pending.update(names)
