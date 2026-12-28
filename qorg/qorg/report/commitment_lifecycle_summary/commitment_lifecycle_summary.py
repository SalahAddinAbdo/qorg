from qorg.qorg.enterprise_foundation.report_security import require_company, visible_companies, parent_condition, append_parent_scope
import frappe
from frappe import _
from frappe.utils import flt
from qorg.qorg.finance_period_control.period_balances import COMMITMENT_STAGES

def execute(filters=None):
    f=frappe._dict(filters or {})
    if not f.company or not f.budget_period:return [],[],_("Select Company and Budget Period")
    cond=["cl.company=%s","ce.commitment_period=%s","ce.stage in %s","cl.docstatus<2"]
    require_company(f.company)
    vals=[f.company,f.budget_period,COMMITMENT_STAGES]
    append_parent_scope(cond,vals,"Commitment Ledger","cl",{"company":f.company})
    if f.project:cond.append("ce.project=%s");vals.append(f.project)
    if f.budget_line:cond.append("ce.budget_line=%s");vals.append(f.budget_line)
    rows=frappe.db.sql("select cl.name ledger,ce.project,ce.budget_line,cl.currency,cl.lifecycle_status,sum(case when ce.stage='Requested' and ce.direction='Increase' then ce.base_amount when ce.stage='Requested' then -ce.base_amount else 0 end) requested,sum(case when ce.stage='Ordered' and ce.direction='Increase' then ce.base_amount when ce.stage='Ordered' then -ce.base_amount else 0 end) ordered,sum(case when ce.stage='Contracted' and ce.direction='Increase' then ce.base_amount when ce.stage='Contracted' then -ce.base_amount else 0 end) contracted,sum(case when ce.stage='Invoiced' and ce.direction='Increase' then ce.base_amount when ce.stage='Invoiced' then -ce.base_amount else 0 end) invoiced,sum(case when ce.direction='Increase' then ce.base_amount else -ce.base_amount end) open_commitment,cl.last_reference_doctype,cl.last_reference_name from `tabCommitment Entry` ce inner join `tabCommitment Ledger` cl on cl.name=ce.parent where "+" and ".join(cond)+" group by cl.name,ce.project,ce.budget_line having open_commitment>0.005 order by ce.project,ce.budget_line,cl.modified desc",tuple(vals),as_dict=True)
    # Use all eligible chains for the visible budget lines so coverage is not
    # allocated differently solely because the user cannot read another ledger.
    from qorg.qorg.finance_period_control.receipt_coverage import receipt_coverage
    if rows:
        names=sorted({r.budget_line for r in rows if r.budget_line})
        ledgers=[frappe.get_doc("Commitment Ledger",name) for name in frappe.get_all(
            "Commitment Ledger",filters={"company":f.company,"budget_line":["in",names],"docstatus":["<",2]},pluck="name")] if names else []
        coverage=receipt_coverage(ledgers)
        currency=frappe.get_cached_value("Company",f.company,"default_currency")
        for row in rows:
            row.currency=currency
            row.raw_open_commitment=flt(row.open_commitment)
            row.receipt_gl_coverage=min(row.raw_open_commitment,coverage.get((row.ledger,f.budget_period),0))
            row.open_commitment=max(row.raw_open_commitment-row.receipt_gl_coverage,0)
    cols=[{"label":_("Ledger"),"fieldname":"ledger","fieldtype":"Link","options":"Commitment Ledger","width":160,"sticky":True},{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":160,"sticky":True},{"label":_("Budget Line"),"fieldname":"budget_line","fieldtype":"Link","options":"Budget Line","width":230},{"label":_("Status"),"fieldname":"lifecycle_status","width":120},{"label":_("Requested"),"fieldname":"requested","fieldtype":"Currency","options":"currency","width":110},{"label":_("Ordered"),"fieldname":"ordered","fieldtype":"Currency","options":"currency","width":110},{"label":_("Contracted"),"fieldname":"contracted","fieldtype":"Currency","options":"currency","width":110},{"label":_("Invoiced"),"fieldname":"invoiced","fieldtype":"Currency","options":"currency","width":110},{"label":_("Raw Open Commitment"),"fieldname":"raw_open_commitment","fieldtype":"Currency","options":"currency","width":130},{"label":_("Receipt GL Coverage of Commitments"),"fieldname":"receipt_gl_coverage","fieldtype":"Currency","options":"currency","width":150},{"label":_("Effective Open Commitment"),"fieldname":"open_commitment","fieldtype":"Currency","options":"currency","width":110},{"label":_("Reference"),"fieldname":"last_reference_name","fieldtype":"Dynamic Link","options":"last_reference_doctype","width":160},{"fieldname":"currency","fieldtype":"Link","options":"Currency","hidden":1}]
    summary=[{"value":sum(flt(r.open_commitment) for r in rows),"label":_("Open Commitments"),"datatype":"Currency"},{"value":len(rows),"label":_("Active Period Ledgers"),"datatype":"Int"}]
    return cols,rows,None,None,summary
