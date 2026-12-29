import frappe
from frappe.utils import flt
from qorg.qorg.finance_period_control.source_reconciliation import EPSILON,bounded_key,carry_lineage,reverse_capacity
REVERSAL_TOKEN = object()

def payment_submit(doc,method=None):
    """Payment is information only. Allocate once over all invoice lines and split targets."""
    refs = [ref for ref in doc.references if ref.reference_doctype == "Purchase Invoice" and flt(ref.allocated_amount) > EPSILON]
    if not refs:
        return
    # Acquire all affected ledger locks in a stable order before appending events.
    names = frappe.get_all("Commitment Ledger", filters={"company": doc.company, "docstatus": ["<", 2],
        "entries.reference_doctype": "Purchase Invoice", "entries.reference_name": ["in", sorted({r.reference_name for r in refs})]},
        pluck="name", distinct=True)
    for name in sorted(set(names)):
        frappe.db.get_value("Commitment Ledger", name, "name", for_update=True)
    for ref in refs:
        if ref.reference_doctype!="Purchase Invoice" or flt(ref.allocated_amount)<=EPSILON:continue
        inv=frappe.get_doc("Purchase Invoice",ref.reference_name)
        rows=list(inv.items)
        weights=[abs(flt(row.get("base_net_amount") if row.get("base_net_amount") is not None else row.get("base_amount"))) for row in rows]
        total=sum(weights)
        if not total:continue
        # For a supplier payment, allocation is in party account currency.
        rate_field = "source_exchange_rate" if doc.get("payment_type") == "Receive" else "target_exchange_rate"
        base=flt(ref.allocated_amount)*flt(doc.get(rate_field) or 1)
        for row,weight in zip(rows,weights):
            names=frappe.get_all("Commitment Ledger",filters={"company":doc.company,"docstatus":["<",2],"entries.reference_doctype":"Purchase Invoice","entries.reference_name":inv.name,"entries.source_row":row.name},pluck="name",distinct=True)
            targets=[]
            for name in names:
                ledger=frappe.get_doc("Commitment Ledger",name,for_update=True)
                for original in ledger.entries:
                    if original.reference_doctype=="Purchase Invoice" and original.reference_name==inv.name and original.source_row==row.name and original.stage=="Invoiced" and original.direction=="Increase" and not original.get("reverses_event_key"):
                        targets.append((ledger,original,abs(flt(original.base_amount))))
            denominator=sum(x[2] for x in targets)
            if not denominator:continue
            changed={}
            for ledger,original,target_weight in targets:
                amount=base*weight/total*target_weight/denominator
                if amount<=EPSILON:continue
                key=bounded_key(f"PAYINFO|{doc.name}|{ref.name}|{row.name}|{ledger.name}|{original.event_key}")
                legacy=bounded_key(f"PAYINFO|{doc.name}|{ref.name}|{row.name}|{ledger.name}")
                if any(e.event_key in (key,legacy) for e in ledger.entries):continue
                ledger.append("entries",{"stage":"Paid","posting_date":doc.posting_date,"reference_doctype":"Payment Entry","reference_name":doc.name,"source_row":ref.name,"event_key":key,"amount":amount,"base_amount":amount,"company_currency":original.company_currency,"direction":"Increase","budget_line":original.budget_line,"project":original.project,"funding_agreement":original.funding_agreement,"donor":original.donor,"cost_distribution_row":original.cost_distribution_row,"source_parent_doctype":"Purchase Invoice","source_parent_name":inv.name,"source_parent_row":row.name,"commitment_effect":"Information Only","matching_status":"Not Applicable","remarks":"Payment allocated to invoice target; no budget effect"})
                changed[ledger.name]=ledger
            for ledger in changed.values():ledger.save(ignore_permissions=True)

def _copy_reversal(original,doc,key,direction):
    fields=("stage","amount","base_amount","company_currency","transaction_currency","transaction_amount","conversion_rate","net_base_amount","tax_base_amount","charge_base_amount","discount_base_amount","amount_policy","budget_line","project","funding_agreement","donor","cost_distribution_row","cost_distribution_ledger","allocation_percentage","distribution_snapshot","commitment_period","actual_period","origin_period","control_policy","source_parent_doctype","source_parent_name","source_parent_row","gl_entry","matched_base_amount")
    data={f:original.get(f) for f in fields};data.update({"posting_date":doc.get("posting_date") or frappe.utils.today(),"reference_doctype":doc.doctype,"reference_name":doc.name,"source_row":original.source_row,"event_key":key,"direction":direction,"reverses_event_key":original.event_key,"original_event_key":original.event_key,"adjustment_type":"Cancellation","adjustment_period":None,"commitment_effect":"Decrease Open Commitment" if direction=="Decrease" and original.stage in ("Requested","Reserved","Ordered","Contracted","Invoiced") else "Increase Open Commitment" if direction=="Increase" and original.stage in ("Requested","Reserved","Ordered","Contracted","Invoiced") else "Information Only","remarks":"Exact automatic cancellation reversal"});return data

def cancel_source(doc,method=None):
    names = frappe.get_all("Commitment Ledger",filters={"company":doc.company,"docstatus":["<",2],"entries.reference_doctype":doc.doctype,"entries.reference_name":doc.name},pluck="name",distinct=True)
    for name in sorted(set(names)):
        frappe.db.get_value("Commitment Ledger", name, "name", for_update=True)
    for name in sorted(set(names)):
        ledger=frappe.get_doc("Commitment Ledger",name,for_update=True)
        originals=[e for e in list(ledger.entries) if e.adjustment_type!="Cancellation" and (
            (e.reference_doctype==doc.doctype and e.reference_name==doc.name)
            or (doc.doctype=="Purchase Invoice" and e.reference_doctype=="GL Entry" and e.source_parent_doctype=="Purchase Invoice" and e.source_parent_name==doc.name and e.direction=="Decrease"))]
        for original in originals:
            if original.direction=="Increase" and any(e.get("carry_forward_key") and e.get("reverses_event_key")==original.event_key and e.direction=="Decrease" and reverse_capacity(ledger,e)>EPSILON for e in ledger.entries):
                frappe.throw("Commitment was carried to a later Budget Period. Reopen/reconcile the original period before cancellation.")
            key=bounded_key(f"CANCEL|{doc.doctype}|{doc.name}|{original.event_key}")
            if any(e.event_key==key for e in ledger.entries):continue
            reversal = ledger.append("entries",_copy_reversal(original,doc,key,"Decrease" if original.direction=="Increase" else "Increase"))
            reversal._commitment_reversal = REVERSAL_TOKEN
        ledger.save(ignore_permissions=True)
