"""Row-level commitment routing, independent of optional procurement workflows."""
import frappe
from frappe.utils import flt
from qorg.qorg.finance_period_control import source_reconciliation as sr
from qorg.qorg.finance_period_control.distribution_bridge import append_distributed, _rows, split_snapshot


def _po_linked(row):
    return bool(row.get("material_request") or row.get("material_request_item"))


def _pi_linked(row):
    return bool(row.get("purchase_order") or row.get("po_detail"))


def tracked(doc, row):
    """Standard, non-budgeted rows must not create a QOrg commitment."""
    return bool(sr.row_budget_line(row) or _rows(doc,row.name))


def upstream(doc, row):
    if doc.doctype == "Purchase Order" and _po_linked(row):
        return "Material Request", row.get("material_request_item"), "Requested"
    if doc.doctype == "Purchase Receipt":
        if row.get("purchase_order") or row.get("purchase_order_item"):
            return "Purchase Order", row.get("purchase_order_item"), None
        if row.get("material_request") or row.get("material_request_item"):
            return "Material Request", row.get("material_request_item"), None
    if doc.doctype == "Purchase Invoice":
        if _pi_linked(row):
            return "Purchase Order", row.get("po_detail"), "Ordered"
        if row.get("purchase_receipt") or row.get("pr_detail"):
            return "Purchase Receipt", row.get("pr_detail"), None
    return None, None, None


def upstream_candidates(doc, row):
    source_doctype, source_row, stage = upstream(doc,row)
    if not source_row or not stage:
        return
    names = frappe.get_all("Commitment Ledger", filters={"company":doc.company,"docstatus":["<",2],
        "entries.reference_doctype":source_doctype,"entries.source_row":source_row,
        "entries.stage":stage,"entries.direction":"Increase"}, pluck="name", distinct=True, order_by="name")
    for name in names:
        ledger=frappe.get_doc("Commitment Ledger",name)
        for original in ledger.entries:
            if original.reference_doctype==source_doctype and original.source_row==source_row and original.stage==stage and original.direction=="Increase":
                for event in sr.carry_lineage(ledger,original):
                    yield ledger,event


def conversion_plan(doc, row, amount, reserved=None, dimension=None):
    """Release no more than the surviving upstream amount; never another company."""
    if amount <= sr.EPSILON:
        return []
    reserved = {} if reserved is None else reserved
    result=[]
    remaining=amount
    for ledger,original in upstream_candidates(doc,row):
        if dimension and (original.project,original.budget_line)!=dimension:continue
        key=(ledger.name,original.event_key)
        # Replayed source hooks must not consume a further part of the upstream row.
        if any(e.reference_doctype==doc.doctype and e.reference_name==doc.name
               and e.source_row==row.name and e.get("reverses_event_key")==original.event_key
               and e.direction=="Decrease" for e in ledger.entries):
            return []
        take=min(max(sr.reverse_capacity(ledger,original)-reserved.get(key,0),0),remaining)
        if take>sr.EPSILON:
            result.append((ledger,original,take))
            reserved[key]=reserved.get(key,0)+take
            remaining-=take
        if remaining<=sr.EPSILON:
            break
    return result


def _release_upstream(doc,row,amount,dimension=None):
    grouped={}
    for ledger,original,take in conversion_plan(doc,row,amount,dimension=dimension):
        ledger=grouped.setdefault(ledger.name,ledger)
        proxy=frappe._dict(row.as_dict())
        proxy.budget_line=original.budget_line
        proxy.project=original.project
        source_doctype,source_row,stage=upstream(doc,row)
        sr._append(ledger,stage,doc,proxy,take,"Decrease","Decrease Open Commitment",
                   source_doctype,source_row,f"Converted by {doc.doctype} {doc.name}",original=original)
    for ledger in grouped.values():
        ledger.save(ignore_permissions=True)


def _track_rows(doc,stage,effect):
    for row in doc.get("items") or []:
        if not tracked(doc,row):
            continue
        source_doctype,source_row,_=upstream(doc,row)
        # Deterministic source keys also cover standard standalone or mixed rows
        # without requiring an extended Procurement Process.
        append_distributed(stage,doc,row,"Increase",effect,
                           f"{doc.doctype} source row",source_doctype,source_row)
        if stage in ("Ordered","Invoiced"):
            amounts={}
            for part in split_snapshot(doc,row):
                target=part["target"]
                line=target.budget_line if target else sr.row_budget_line(row)
                project=target.project if target else row.get("project") or doc.get("project") or frappe.db.get_value("Budget Line",line,"project")
                dim=(project,line)
                amounts[dim]=amounts.get(dim,0)+part["snapshot"]["base_amount"]
            for dim,amount in amounts.items():_release_upstream(doc,row,amount,dim)


def material_request_submit(doc,method=None):
    if doc.material_request_type=="Purchase":
        _track_rows(doc,"Requested","Increase Open Commitment")


def purchase_order_submit(doc,method=None):
    _track_rows(doc,"Ordered","Increase Open Commitment")


def purchase_invoice_submit(doc,method=None):
    if doc.get("is_return"):
        from qorg.qorg.finance_period_control.returns_v2 import invoice_return
        return invoice_return(doc,method)
    _track_rows(doc,"Invoiced","Increase Open Commitment")
    from qorg.qorg.finance_period_control.gl_matching_v2 import reconcile
    if any(tracked(doc,row) for row in doc.get("items") or []):
        return reconcile(doc)


def purchase_receipt_submit(doc,method=None):
    if doc.get("is_return"):
        from qorg.qorg.finance_period_control.returns_v2 import receipt_return
        return receipt_return(doc,method)
    _track_rows(doc,"Received","Information Only")
