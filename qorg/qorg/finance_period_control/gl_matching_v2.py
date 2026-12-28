"""Reconcile an invoice commitment only with eligible, active GL amounts."""
import frappe
from frappe.utils import flt
from qorg.qorg.finance_period_control.actuals import ASSET_TYPES
from qorg.qorg.finance_period_control.source_reconciliation import EPSILON,bounded_key,event_amount,reverse_capacity,carry_lineage


def _field(meta,name):
    return meta.has_field(name)


def _gl_rows(doc):
    meta=frappe.get_meta("GL Entry")
    optional=[x for x in ("voucher_detail_no","budget_line","project","funding_agreement","donor") if _field(meta,x)]
    cols=",".join("gl.`%s`"%x for x in optional)
    return frappe.db.sql("select gl.name,gl.posting_date,gl.debit,gl.credit,gl.account"+(","+cols if cols else "")+
        " from `tabGL Entry` gl where gl.docstatus=1 and gl.is_cancelled=0 and gl.company=%s and gl.voucher_type='Purchase Invoice' and gl.voucher_no=%s order by gl.posting_date,gl.creation,gl.name",(doc.company,doc.name),as_dict=True)


def _consumed(gl_name):
    return flt(frappe.db.sql("""select coalesce(sum(case when ce.direction='Decrease' then ce.matched_base_amount else -ce.matched_base_amount end),0)
        from `tabCommitment Entry` ce join `tabCommitment Ledger` cl on cl.name=ce.parent
        where ce.gl_entry=%s and cl.docstatus<2""",gl_name)[0][0])


def _eligible(gl,event,company,selection_date):
    # Actuals are selected by budget_line, so an untagged GL cannot release it.
    if not event.get("budget_line") or gl.get("budget_line")!=event.budget_line:return False
    for field in ("project","funding_agreement","donor"):
        if gl.get(field) and event.get(field) and gl.get(field)!=event.get(field):return False
    if gl.get("voucher_detail_no") and gl.voucher_detail_no!=event.source_row:return False
    basis=frappe.db.get_value("Budget Line",event.budget_line,"recognition_basis") or "Expense Only"
    account=frappe.db.get_value("Account",gl.account,["root_type","account_type"],as_dict=True)
    if not account:return False
    asset=account.root_type=="Asset" and account.account_type in ASSET_TYPES
    expense=account.root_type=="Expense"
    base = asset if basis=="Asset Acquisition" else (asset or (expense and account.account_type!="Depreciation")) if basis=="Expense and Asset Acquisition" else expense
    from qorg.qorg.finance_period_control.account_policy import account_selection
    selection=account_selection(company,selection_date,basis)
    if gl.account in selection["excluded"]:return False
    if not selection["enabled"]:return base
    included=gl.account in selection["included"]
    return included if selection["mode"]=="Replace Recognition Basis" else base or included


def reconcile(doc,method=None):
    if doc.get("is_return"):return {"invoice":doc.name,"unmatched_gl":{}}
    # Serialise reconciliation of the same standard invoice before reading match balances.
    frappe.db.get_value("Purchase Invoice",doc.name,"name",for_update=True)
    gls=_gl_rows(doc)
    consumed={g.name:_consumed(g.name) for g in gls if flt(g.debit)>flt(g.credit)}
    available={g.name:max(flt(g.debit)-flt(g.credit)-consumed.get(g.name,0),0) for g in gls}
    names=frappe.get_all("Commitment Ledger",filters={"company":doc.company,"docstatus":["<",2],"entries.reference_doctype":"Purchase Invoice","entries.reference_name":doc.name},pluck="name",distinct=True,order_by="name")
    from qorg.qorg.finance_period_control.cross_period import resolve_event_period
    for name in names:
        ledger=frappe.get_doc("Commitment Ledger",name)
        events=[e for e in ledger.entries if e.reference_doctype=="Purchase Invoice" and e.reference_name==doc.name and e.stage=="Invoiced" and e.direction=="Increase" and not e.get("reverses_event_key")]
        events=[entry for source in events for entry in carry_lineage(ledger,source)]
        changed=False
        for original in events:
            need=reverse_capacity(ledger,original)
            # Native provisional expense reversal may post eligible credit in
            # the same row. Match its NET recognized amount, not gross debit.
            # The remaining recognition pool is shared across split ledgers.
            eligible=[g for g in gls if _eligible(g,original,doc.company,g.posting_date)]
            net_remaining=max(sum(flt(g.debit)-flt(g.credit) for g in eligible)
                              -sum(consumed.get(g.name,0) for g in eligible),0)
            for gl in eligible:
                if need<=EPSILON or net_remaining<=EPSILON:break
                if available[gl.name]<=EPSILON or gl.get("budget_line")!=original.budget_line:continue
                actual_period=resolve_event_period(doc.company,gl.posting_date,original.project,"Actual",True,"Purchase Invoice")
                take=min(need,available[gl.name],net_remaining)
                # Include ledger and original identity, not the amount (retry may see a different remainder).
                key=bounded_key(f"GLMATCH|{gl.name}|{ledger.name}|{original.event_key}")
                if any(e.get("matching_key")==key for e in ledger.entries):continue
                ev=ledger.append("entries",{"stage":"Invoiced","posting_date":gl.posting_date,"reference_doctype":"GL Entry","reference_name":gl.name,"source_row":gl.name,"event_key":key,"amount":take,"base_amount":take,"matched_base_amount":take,"company_currency":original.company_currency,"direction":"Decrease","budget_line":original.budget_line,"project":original.project,"funding_agreement":original.funding_agreement,"donor":original.donor,"cost_distribution_row":original.cost_distribution_row,"source_parent_doctype":"Purchase Invoice","source_parent_name":doc.name,"source_parent_row":original.source_row,"reverses_event_key":original.event_key,"original_event_key":original.event_key,"commitment_effect":"Decrease Open Commitment","matching_status":"Fully Matched" if abs(need-take)<=EPSILON else "Partially Matched","matching_key":key,"gl_entry":gl.name,
                    "commitment_period":original.commitment_period,"origin_period":original.origin_period or original.commitment_period,"actual_period":actual_period,"control_policy":original.control_policy,"remarks":"Eligible GL consumed exactly once"})
                available[gl.name]-=take
                consumed[gl.name]=consumed.get(gl.name,0)+take
                net_remaining-=take
                need-=take
                changed=True
            matched=sum(reverse_capacity(ledger,e) for e in ledger.entries if e.get("reverses_event_key")==original.event_key and e.reference_doctype=="GL Entry" and e.direction=="Decrease")
            matched_status="Fully Matched" if matched>=event_amount(original)-EPSILON else "Partially Matched" if matched>EPSILON else "Not Applicable" if need<=EPSILON else "Pending GL"
            if original.matching_status!=matched_status:
                original.matching_status=matched_status
                changed=True
        if changed:ledger.save(ignore_permissions=True)
    return {"invoice":doc.name,"unmatched_gl":{k:v for k,v in available.items() if v>EPSILON}}


def reconcile_on_update_after_submit(doc,method=None):
    if doc.docstatus==1:return reconcile(doc,method)
