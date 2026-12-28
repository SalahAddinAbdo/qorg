"""Recognize receipt GL against the exact remaining procurement commitment.

The signed event ledger remains the audit trail. Receipt recognition is a live
offset over active Ordered/Invoiced events, not an additional irreversible
release. Cancellation, returns and stock reposting therefore change the offset
as soon as their eligible GL changes. All amounts here use company currency.
"""
from collections import defaultdict

import frappe
from frappe.utils import flt

from .source_reconciliation import EPSILON, carry_lineage, reverse_capacity

def allocate_receipts(pools, candidates):
    """Allocate each signed receipt pool at most once, to its own source chain.

    Prefer invoices naming the receipt, then invoices naming its PO without a
    receipt, then remaining PO commitments. Never cross a budget line, company,
    project, or an explicitly different receipt. Each event is capped globally.
    """
    result = defaultdict(float)
    remaining = {c["key"]: flt(c["amount"]) for c in candidates}
    for pool in sorted(pools, key=lambda p: (p["date"],p["receipt"],p["line"])):
        amount = max(flt(pool["amount"]),0)
        matches = []
        for c in candidates:
            if (c["company"],c["line"],c["project"]) != (pool["company"],pool["line"],pool["project"]):
                continue
            if any(pool.get(f) and c.get(f) and pool[f]!=c[f] for f in ("funding_agreement","donor")):
                continue
            if c["kind"] == "Invoiced":
                if c["receipt"]:
                    if c["receipt"] != pool["receipt"]:
                        continue
                    priority = 0
                elif c["po"] and c["po"] == pool["po"]:
                    priority = 1
                else:
                    continue
            elif c["kind"] == "Ordered" and c["po"] and c["po"] == pool["po"]:
                priority = 2
            else:
                continue
            matches.append((priority,c["date"],c["key"],c))
        # When the posting lacks a dimension, do not guess between different
        # possible donors/funding agreements for the same receipt and line.
        if any(not pool.get(f) and len({m[3].get(f) for m in matches}) > 1
               for f in ("funding_agreement","donor")):
            continue
        for _, __, key, c in sorted(matches, key=lambda x:x[:3]):
            take = min(amount,remaining[key])
            if take <= EPSILON:
                continue
            result[(c["ledger"],c["period"])] += take
            remaining[key] -= take
            amount -= take
            if amount <= EPSILON:
                break
    return dict(result)


def _candidates(ledgers):
    originals = []
    invoice_rows = set()
    for ledger in ledgers:
        # Do not reinterpret pre-event legacy balances or standalone releases.
        if any(e.stage == "Released" and not e.get("reverses_event_key") for e in ledger.entries):
            continue
        for original in ledger.entries:
            if (original.direction != "Increase" or original.get("reverses_event_key")
                    or original.get("carry_forward_key") or original.get("commitment_effect") != "Increase Open Commitment"
                    or original.stage not in ("Ordered","Invoiced")):
                continue
            if original.stage == "Ordered" and original.reference_doctype != "Purchase Order":
                continue
            if original.stage == "Invoiced":
                if original.reference_doctype != "Purchase Invoice":
                    continue
                invoice_rows.add(original.source_row)
            originals.append((ledger,original))
    invoices = {}
    if invoice_rows:
        invoices = {r.name:r for r in frappe.get_all("Purchase Invoice Item",
            filters={"name":["in",sorted(invoice_rows)],"docstatus":1},
            fields=["name","parent","po_detail","pr_detail"])}
    result=[]
    for ledger,original in originals:
        if original.stage == "Invoiced":
            item = invoices.get(original.source_row)
            if not item or item.parent != original.reference_name:
                continue
            po, receipt = item.po_detail, item.pr_detail
            if not po and not receipt:
                continue
        else:
            po, receipt = original.source_row, None
        for event in carry_lineage(ledger,original):
            amount=reverse_capacity(ledger,event)
            if amount <= EPSILON or not event.budget_line or not event.project:
                continue
            result.append({"key":(ledger.name,event.event_key),"ledger":ledger.name,
                "period":event.commitment_period,"kind":original.stage,"po":po,"receipt":receipt,
                "line":event.budget_line,"project":event.project,"company":ledger.company,
                "funding_agreement":event.get("funding_agreement"),"donor":event.get("donor"),
                "date":str(event.posting_date),"amount":amount})
    return result


def _pools(company,candidates):
    from .gl_matching_v2 import _eligible
    po_rows=sorted({c["po"] for c in candidates if c["po"]})
    pr_rows=sorted({c["receipt"] for c in candidates if c["receipt"]})
    fields=["name","parent","purchase_order_item","purchase_receipt_item"]
    items={}
    for field, names in (("purchase_order_item",po_rows),("name",pr_rows)):
        if names:
            items.update({r.name:r for r in frappe.get_all("Purchase Receipt Item",
                filters={field:["in",names],"docstatus":1},fields=fields)})
    if not items:
        return []
    headers={r.name:r for r in frappe.get_all("Purchase Receipt",filters={
        "name":["in",sorted({r.parent for r in items.values()})],"docstatus":1,"company":company},
        fields=["name","is_return","posting_date","return_against"])}
    originals={name:r for name,r in items.items() if r.parent in headers and not headers[r.parent].is_return}
    if not originals:
        return []
    # A return might not retain the purchase_order_item link; resolve from
    # its explicit original receipt item and validate the source header.
    returned=frappe.get_all("Purchase Receipt Item",filters={
        "purchase_receipt_item":["in",sorted(originals)],"docstatus":1},fields=fields)
    return_headers={}
    if returned:
        return_headers={r.name:r for r in frappe.get_all("Purchase Receipt",filters={
            "name":["in",sorted({r.parent for r in returned})],"docstatus":1,"company":company,"is_return":1},
            fields=["name","return_against","posting_date"])}
    reference={r.name:(r,r.parent) for r in originals.values()}
    for row in returned:
        original=originals.get(row.purchase_receipt_item)
        header=return_headers.get(row.parent)
        if header and original and header.return_against==original.parent:
            reference[row.name]=(original,row.parent)
    lines={c["line"]:c["project"] for c in candidates}
    optional=[f for f in ("funding_agreement","donor") if frappe.get_meta("GL Entry").has_field(f)]
    gls=frappe.get_all("GL Entry",filters={"company":company,"voucher_type":"Purchase Receipt",
        "voucher_no":["in",sorted({v for _,v in reference.values()})],"docstatus":1,"is_cancelled":0,
        "budget_line":["in",sorted(lines)]},fields=["name","voucher_no","voucher_detail_no","account",
        "posting_date","budget_line","project","debit","credit",*optional])
    pools={}
    for gl in gls:
        reference_row=reference.get(gl.voucher_detail_no)
        if not reference_row:
            # No allocation by item code, document total or guesswork.
            continue
        original,voucher=reference_row
        if gl.voucher_no!=voucher or gl.budget_line not in lines:
            continue
        project=lines[gl.budget_line]
        if gl.project and gl.project!=project:
            continue
        proxy=frappe._dict(budget_line=gl.budget_line,project=project,source_row=gl.voucher_detail_no)
        if not _eligible(gl,proxy,company,gl.posting_date):
            continue
        key=(original.name,gl.budget_line)
        pool=pools.setdefault(key,{"receipt":original.name,"po":original.purchase_order_item,
            "company":company,"line":gl.budget_line,"project":project,
            "funding_agreement":gl.get("funding_agreement"),"donor":gl.get("donor"),
            "date":str(headers[original.parent].posting_date),"amount":0.0})
        pool["amount"]+=flt(gl.debit)-flt(gl.credit)
        # Net returns on the original receipt and line even if a return
        # omitted a donor/funding dimension. Mixed dimensions remain ambiguous.
        for f in ("funding_agreement","donor"):
            if pool.get(f)!=gl.get(f):
                pool[f]=None
    return list(pools.values())


def receipt_coverage(ledgers):
    candidates=_candidates(ledgers)
    if not candidates:
        return {}
    result=defaultdict(float)
    for company in sorted({c["company"] for c in candidates}):
        company_candidates=[c for c in candidates if c["company"]==company]
        for key,value in allocate_receipts(_pools(company,company_candidates),company_candidates).items():
            result[key]+=value
    return dict(result)
