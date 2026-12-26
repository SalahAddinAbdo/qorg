import frappe
from frappe.utils import flt
from qorg.qorg.finance_period_control.source_reconciliation import EPSILON,row_amount_snapshot,row_budget_line
from qorg.qorg.finance_period_control.returns_amendments import _adjustment,_reverse_capacity

def _ledgers_for_original(doctype,name,row_name=None):
    filters={"docstatus":["<",2],"entries.reference_doctype":doctype,"entries.reference_name":name}
    if row_name:filters["entries.source_row"]=row_name
    return frappe.get_all("Commitment Ledger",filters=filters,pluck="name",distinct=True)
def invoice_return(doc,method=None):
    original_name=doc.get("return_against")
    if not original_name:frappe.throw("Purchase return/credit note requires Return Against")
    for row in doc.items:
        original_row=row.get("purchase_invoice_item") or row.get("pi_detail");remaining=row_amount_snapshot(doc,row)["base_amount"]
        from qorg.qorg.finance_period_control.gl_matching_v2 import _gl_rows, _eligible
        from qorg.qorg.finance_period_control.cross_period import resolve_event_period
        # GL credits already reduce actual; only an unrecognized portion can reduce open commitment.
        credits=[g for g in _gl_rows(doc) if flt(g.credit)>flt(g.debit) and g.get("budget_line")
                 and g.get("voucher_detail_no")==row.name]
        ledgers=_ledgers_for_original("Purchase Invoice",original_name,original_row)
        if not ledgers:continue
        if frappe.get_all("Commitment Ledger",filters={"entries.reference_doctype":doc.doctype,"entries.reference_name":doc.name,"entries.source_row":row.name,"entries.adjustment_type":"Credit Note"},pluck="name",distinct=True):continue
        if not original_row:frappe.throw("Tracked Purchase Invoice return requires an original invoice row reference.")
        # Aggregated GL without a row reference cannot be allocated by guesswork.
        if any(g.get("budget_line") and not g.get("voucher_detail_no") and flt(g.credit)>flt(g.debit) for g in _gl_rows(doc)):
            continue
        for name in ledgers:
            ledger=frappe.get_doc("Commitment Ledger",name)
            candidates=[e for e in ledger.entries if e.reference_doctype=="Purchase Invoice" and e.reference_name==original_name and e.stage=="Invoiced" and e.direction=="Increase" and (not original_row or e.source_row==original_row)]
            for original in candidates:
                for gl in list(credits):
                    if gl.get("budget_line")!=original.budget_line:continue
                    period=resolve_event_period(doc.company,gl.posting_date,original.project,"Actual",True,"Purchase Invoice")
                    selection_date=frappe.db.get_value("Budget Period",period,"to_date") if period else gl.posting_date
                    proxy=frappe._dict(original.as_dict());proxy.source_row=row.name
                    if _eligible(gl,proxy,doc.company,selection_date):
                        remaining=max(remaining-(flt(gl.credit)-flt(gl.debit)),0)
                        credits.remove(gl)
                take=min(remaining,_reverse_capacity(ledger,original))
                if take>EPSILON:_adjustment(ledger,doc,row,original,take,"Credit Note","Invoice return reverses original commitment");remaining-=take
                if remaining<=EPSILON:break
            ledger.save(ignore_permissions=True)
            if remaining<=EPSILON:break
        # ERPNext validates the returned invoice quantities and amounts. A fully matched portion is
        # reversed in ERPNext GL, not as a second commitment decrease.
    return True

def close_purchase_order(doc,method=None):
    if doc.docstatus!=1:return
    if (doc.get("status") or "").lower() not in ("closed","stopped"):
        # Restore previous releases, but never reverse one twice.
        from qorg.qorg.finance_period_control.returns_amendments import purchase_order_reopen
        return purchase_order_reopen(doc,method)
    for row in doc.items:
        for name in _ledgers_for_original("Purchase Order",doc.name,row.name):
            ledger=frappe.get_doc("Commitment Ledger",name)
            for original in [e for e in ledger.entries if e.reference_doctype=="Purchase Order" and e.reference_name==doc.name and e.source_row==row.name and e.stage=="Ordered" and e.direction=="Increase"]:
                remaining=_reverse_capacity(ledger,original)
                if remaining>EPSILON:_adjustment(ledger,doc,row,original,remaining,"Closure Release","PO closed/stopped; unused commitment released")
            ledger.save(ignore_permissions=True)

def receipt_return(doc,method=None):
    original_name=doc.get("return_against")
    if not original_name:return
    for row in doc.items:
        original_row=row.get("purchase_receipt_item") or row.get("pr_detail")
        ledgers=_ledgers_for_original("Purchase Receipt",original_name,original_row)
        if not ledgers:continue
        if frappe.get_all("Commitment Ledger",filters={"entries.reference_doctype":doc.doctype,"entries.reference_name":doc.name,"entries.source_row":row.name,"entries.adjustment_type":"Purchase Return"},pluck="name",distinct=True):continue
        if not original_row:frappe.throw("Tracked Purchase Receipt return requires an original receipt row reference.")
        amount=row_amount_snapshot(doc,row)["base_amount"]
        for name in ledgers:
            ledger=frappe.get_doc("Commitment Ledger",name)
            for original in ledger.entries[:]:
                if original.reference_doctype!="Purchase Receipt" or original.reference_name!=original_name or original.source_row!=original_row or original.stage!="Received" or original.direction!="Increase":continue
                take=min(amount,_reverse_capacity(ledger,original))
                if take>EPSILON:
                    _adjustment(ledger,doc,row,original,take,"Purchase Return","Receipt return; information only")
                    amount-=take
                if amount<=EPSILON:break
            ledger.save(ignore_permissions=True)
            if amount<=EPSILON:break
    return True
