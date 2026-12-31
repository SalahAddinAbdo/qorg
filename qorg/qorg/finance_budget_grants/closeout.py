from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import cint, flt
from .commitments import get_open_commitments
from .reconciliation import audit_financial_integrity

def _exists(doctype): return frappe.db.exists("DocType",doctype)
def _count(doctype,filters): return frappe.db.count(doctype,filters) if _exists(doctype) else 0
def _has(doctype,field): return bool(_exists(doctype) and frappe.get_meta(doctype).has_field(field))
def _project_count(doctype, project, extra=None):
    """Count distinct parents using both header and actual child project links."""
    if not _exists(doctype):
        return None
    meta = frappe.get_meta(doctype)
    project_fields = ("project", "qorg_project", "custom_project")
    parent_names = set()
    applicable = False
    for field in project_fields:
        if not meta.has_field(field):
            continue
        applicable = True
        parent_names.update(frappe.get_all(doctype, filters={**(extra or {}), field: project}, pluck="name"))
    for df in meta.fields:
        if df.fieldtype != "Table" or not df.options or not _exists(df.options):
            continue
        child = frappe.get_meta(df.options)
        for field in project_fields:
            if not child.has_field(field):
                continue
            applicable = True
            names = frappe.get_all(df.options, filters={"parenttype": doctype, "parentfield": df.fieldname, field: project}, pluck="parent", distinct=True)
            if names:
                parent_names.update(frappe.get_all(doctype, filters={**(extra or {}), "name": ["in", names]}, pluck="name"))
    return len(parent_names) if applicable else None

def closeout_gate(project):
    checks=[]
    def add(code,status,message,amount=0,count=0): checks.append({"code":code,"status":status,"message":message,"amount":flt(amount),"count":count})
    company = frappe.db.get_value("Project", project, "company")
    if not company:
        frappe.throw(_("Project must have a Company for financial closeout."))
    currency = frappe.get_cached_value("Company", company, "default_currency")
    commitments=get_open_commitments(project=project, company=company, currency=currency).get("open_commitment",0)
    add("OPEN_COMMITMENTS","Blocked" if commitments>0 else "Passed","Open procurement and contractual commitments.",commitments)
    advances=_advance_balances(project)
    open_advances={cur:amount for cur,amount in advances.items() if amount>0}
    detail=", ".join(f"{cur}: {amount}" for cur,amount in sorted(open_advances.items()))
    add("UNSETTLED_ADVANCES","Blocked" if open_advances else "Passed","Unsettled employee advances. "+detail,advances.get(currency,0))
    changes=_project_count("Project Change Request",project,{"docstatus":["<",2],"status":["not in",["Implemented","Closed","Rejected","Cancelled"]]}) or 0
    add("OPEN_CHANGE_REQUESTS","Blocked" if changes else "Passed","Open project change requests.",count=changes)
    _document_checks(project,add)
    _asset_stock_checks(project,add)
    _reporting_checks(project,add)
    integrity=audit_financial_integrity(project)
    add("FINANCIAL_RECONCILIATION","Blocked" if integrity["error_count"] else ("Warning" if integrity["warning_count"] else "Passed"),"Financial reconciliation findings.",count=integrity["finding_count"])
    agreements=_count("Funding Agreement",{"project":project,"docstatus":1,"status":["not in",["Closed","Cancelled"]]})
    add("GRANT_CLOSEOUT","Blocked" if agreements else "Passed","Funding agreements not financially closed.",count=agreements)
    return {"project":project,"status":"Blocked" if any(x["status"]=="Blocked" for x in checks) else ("Warning" if any(x["status"]=="Warning" for x in checks) else "Passed"),"checks":checks}

def _document_checks(project,add):
    specs=(
      ("Purchase Order",{"docstatus":1,"status":["in",["To Receive and Bill","To Bill","To Receive"]]},"OPEN_PURCHASE_ORDERS"),
      ("Purchase Invoice",{"docstatus":1,"outstanding_amount":["!=",0]},"UNPAID_PURCHASE_INVOICES"),
      ("Sales Invoice",{"docstatus":1,"outstanding_amount":["!=",0]},"UNPAID_SALES_INVOICES"),
      ("Expense Claim",{"docstatus":1,"approval_status":"Approved","status":["in",["Unpaid","Partially Paid"]]},"UNPAID_EXPENSE_CLAIMS"),
      ("Journal Entry",{"docstatus":0},"DRAFT_JOURNAL_ENTRIES"),
      ("Payment Entry",{"docstatus":0},"DRAFT_PAYMENT_ENTRIES"),
      ("Stock Entry",{"docstatus":0},"DRAFT_STOCK_ENTRIES"),
      ("Shared Cost Allocation Run",{"docstatus":1,"run_status":["in",["Approved","Journal Draft Created","Reversal Draft Created"]]},"PENDING_SHARED_COST_POSTING"),
      ("Service Allowance Accrual",{"docstatus":1,"operational_status":["in",["Approved","Journal Draft Created"]]},"PENDING_ALLOWANCE_POSTING"),
    )
    for doctype,extra,code in specs:
        count=_project_count(doctype,project,extra)
        add(code,"Not Applicable" if count is None else ("Blocked" if count else "Passed"),doctype+" items requiring closure.",count=count or 0)

def _asset_stock_checks(project,add):
    for doctype,code in (("Asset Movement","OPEN_ASSET_MOVEMENTS"),("Asset Custody","OPEN_ASSET_CUSTODY"),("Stock Handover","OPEN_STOCK_HANDOVERS")):
        count=_project_count(doctype,project,{"docstatus":["<",2]})
        add(code,"Not Applicable" if count is None else ("Warning" if count else "Passed"),doctype+" records require disposition review.",count=count or 0)

def _reporting_checks(project,add):
    overdue=0; pending_receipts=0; refundable=0
    if _exists("Funding Agreement"):
        for name in frappe.get_all("Funding Agreement",filters={"project":project,"docstatus":1},pluck="name"):
            doc=frappe.get_doc("Funding Agreement",name)
            overdue += sum(1 for row in doc.reporting_schedule if row.status not in ("Submitted","Accepted") and row.due_date and str(row.due_date) <= frappe.utils.nowdate())
            pending_receipts += sum(1 for row in doc.installments if row.status not in ("Received","Cancelled") and flt(row.amount)>flt(row.received_amount))
            refundable += abs(flt(doc.refundable_balance))
    add("OVERDUE_DONOR_REPORTS","Blocked" if overdue else "Passed","Overdue donor reports.",count=overdue)
    add("OUTSTANDING_FUNDING_INSTALLMENTS","Warning" if pending_receipts else "Passed","Funding installments not fully received.",count=pending_receipts)
    add("REFUNDABLE_BALANCE","Blocked" if refundable else "Passed","Refundable donor balance must be cleared before closeout.",amount=refundable)

def refresh_project_closeout(doc,method=None):
    if not doc.get("project"):
        for field, value in (("open_commitments_amount", 0), ("unsettled_advances_amount", 0),
                             ("financial_closeout_status", "Not Assessed")):
            if doc.meta.has_field(field):
                doc.set(field, value)
        return
    gate=closeout_gate(doc.project)
    for field,code in (("open_commitments_amount","OPEN_COMMITMENTS"),("unsettled_advances_amount","UNSETTLED_ADVANCES")):
        if doc.meta.has_field(field): doc.set(field,next(x["amount"] for x in gate["checks"] if x["code"]==code))
    if doc.meta.has_field("financial_closeout_status"): doc.financial_closeout_status=gate["status"]
    return gate

def validate_project_closeout(doc, method=None, *, final=False):
    """Draft assessments may remain incomplete; submission always checks live data."""
    gate = refresh_project_closeout(doc)
    if not gate:
        return
    financial = cint(doc.get("financial_closeout_completed"))
    grant = cint(doc.get("grant_closeout_completed"))
    blockers = [x["code"] for x in gate["checks"] if x["status"] == "Blocked"]
    financial_blockers = [code for code in blockers if code != "GRANT_CLOSEOUT"]
    if grant and not financial:
        frappe.throw(_("Grant closeout requires Financial Closeout Completed."))
    effective_blockers = blockers if final or grant else financial_blockers if financial else []
    if effective_blockers:
        frappe.throw(_("Project closeout is blocked by: {0}.").format(", ".join(effective_blockers)))
    if final:
        if not financial:
            frappe.throw(_("Confirm Financial Closeout Completed before submitting Project Closure."))
        if _count("Funding Agreement", {"project": doc.project, "docstatus": 1}) and not grant:
            frappe.throw(_("Confirm Grant Closeout Completed before submitting a funded Project Closure."))
    return gate


def _advance_balances(project):
    if not _exists("Employee Advance"):
        return {}
    meta = frappe.get_meta("Employee Advance")
    project_fields=[f for f in ("project","qorg_project","custom_project") if meta.has_field(f)]
    if not project_fields:return {}
    fields=("advance_amount","paid_amount","claimed_amount","return_amount")
    if not all(meta.has_field(field) for field in fields):
        frappe.throw(_("Employee Advance settlement fields are missing. Verify HRMS integration before project closeout."))
    rows={}
    for field in project_fields:
        for row in frappe.get_all("Employee Advance",filters={"docstatus":1,field:project},fields=["name","currency",*fields]):
            rows[row.name]=row
    balances={}
    for row in rows.values():
        currency=row.currency or _("Unknown currency")
        amount=max(flt(row.advance_amount)-flt(row.paid_amount),0)+max(flt(row.paid_amount)-flt(row.claimed_amount)-flt(row.return_amount),0)
        balances[currency]=balances.get(currency,0)+amount
    return balances


def _unsettled_advances(project):
    # Compatibility: return only the company-currency amount, never a mixed total.
    company=frappe.db.get_value("Project",project,"company")
    currency=frappe.get_cached_value("Company",company,"default_currency")
    return _advance_balances(project).get(currency,0)
