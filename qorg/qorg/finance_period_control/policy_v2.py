import frappe
from frappe import _
from frappe.utils import flt
from qorg.qorg.finance_period_control.actuals import actual_for_line
from qorg.qorg.finance_period_control.period_balances import open_commitment_for_period
from qorg.qorg.finance_period_control.service import resolve_budget_period
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting


def policy(company,project=None):
    p=project and frappe.db.get_value("Project",project,"qorg_budget_control_policy")
    if p=="Disabled":return "Disabled"
    if p in ("Warn","Stop"):return p
    company_enabled = get_company_effective_setting(
        "enable_budget_control",
        company,
        default=0,
    )
    if not frappe.utils.cint(company_enabled):return "Disabled"
    action = get_company_effective_setting(
        "commitment_control_action",
        company,
        default="Stop",
    )
    return action if action in ("Warn", "Stop") else "Stop"

def check_period_flags(period,transaction_type):
    if transaction_type=="Commitment" and not period.allow_commitments:frappe.throw(_("Budget Period {0} does not allow commitments").format(period.name))
    if transaction_type=="Actual" and not period.allow_actuals:frappe.throw(_("Budget Period {0} does not allow actual postings").format(period.name))

def evaluate(company,project,budget_line,posting_date,pending_amount,reference_doctype=None):
    mode=policy(company,project)
    if mode=="Disabled":return {"policy":mode,"allowed":True}
    period,source=resolve_budget_period(company,posting_date,project,require_open=True,reference_doctype=reference_doctype,transaction_type="Commitment")
    check_period_flags(period,"Commitment")
    from qorg.qorg.finance_period_control.currency_basis import period_allocation_base
    line=frappe.get_doc("Budget Line",budget_line)
    budget=period_allocation_base(line,period.name,frappe.get_cached_value("Company",company,"default_currency"))
    actual=actual_for_line(company,budget_line,period.from_date,period.to_date)
    committed=open_commitment_for_period(budget_line,period.name,company)
    from qorg.qorg.shared_cost_allocation.forecast import pending_shared_cost
    shared=pending_shared_cost(company,budget_line,period.from_date,period.to_date)
    available=budget-actual-committed-shared;after=available-flt(pending_amount)
    result={"policy":mode,"period":period.name,"period_source":source,"budget":budget,"actual":actual,"commitment":committed,"pending_shared_costs":shared,"pending":flt(pending_amount),"available_before":available,"available_after":after,"allowed":after>=-0.005}
    if not result["allowed"]:
        msg=_("Budget control {0}: Budget Line {1}, Period {2}, available {3}, requested {4}, shortage {5}").format(mode,budget_line,period.name,available,pending_amount,abs(after))
        if mode=="Stop":frappe.throw(msg)
        frappe.msgprint(msg,title=_("Budget Warning"),indicator="orange")
    return result

def validate_document(doc,method=None):
    # Frappe validates docstatus=1 during submission. Never skip that path.
    if doc.docstatus==2 or doc.get("is_return"):return
    if doc.doctype=="Material Request" and doc.get("material_request_type")!="Purchase":return
    from qorg.qorg.finance_period_control.distribution_bridge import split_snapshot, _rows
    from qorg.qorg.finance_period_control.routing_v2 import conversion_plan
    from qorg.qorg.finance_period_control.source_reconciliation import row_budget_line
    grouped={}
    date=doc.get("posting_date") or doc.get("transaction_date") or frappe.utils.today()
    work=[]
    for row in doc.get("items") or []:
        bl=row_budget_line(row);project=row.get("project") or doc.get("project")
        if not bl and not _rows(doc,row.name):
            if project and policy(doc.company,project)!="Disabled":
                frappe.throw(_("A Budget Line is required for period-controlled Project {0}.").format(project))
            continue
        parts=split_snapshot(doc,row)
        for part in parts:
            target=part["target"]
            line=target.budget_line if target else bl
            if not line:
                scope=target.project if target else project
                if scope and policy(doc.company,scope)!="Disabled":
                    frappe.throw(_("A Budget Line is required for period-controlled Project {0}.").format(scope))
                continue
            details=frappe.db.get_value("Budget Line",line,["project","is_group","status"],as_dict=True)
            scope=target.project if target else project or (details and details.project)
            if not details or not scope or details.project!=scope or frappe.db.get_value("Project",scope,"company")!=doc.company:
                frappe.throw(_("Budget Line and Project Company must match the transaction."))
            if details.is_group:
                frappe.throw(_("Select a detailed Budget Line, not a group."))
            if doc.docstatus==1 and details.status!="Approved":
                frappe.throw(_("Budget Line must be approved before submitting the transaction."))
            if policy(doc.company,scope)=="Disabled":continue
            work.append((row,scope,line,part["snapshot"]["base_amount"]))
    if doc.docstatus==1:
        # Serialise competing controlled documents per budget line before reading balances.
        for line in sorted({item[2] for item in work}):
            details=frappe.db.get_value("Budget Line",line,["is_group","status"],as_dict=True,for_update=True)
            if not details or details.is_group or details.status!="Approved":
                frappe.throw(_("Budget Line must be an approved detailed line before submitting the transaction."))
    reserved={}
    by_row={}
    for row,scope,line,amount in work:
        period=resolve_budget_period(doc.company,date,scope,require_open=True,reference_doctype=doc.doctype,transaction_type="Commitment")[0]
        key=(scope,line,period.name)
        grouped[key]=grouped.get(key,0)+amount
        row_key=(row.name,scope,line)
        by_row.setdefault(row_key,(row,0))
        by_row[row_key]=(row,by_row[row_key][1]+amount)
        if doc.doctype=="Purchase Invoice":
            actual_period=resolve_budget_period(doc.company,date,scope,require_open=True,reference_doctype=doc.doctype,transaction_type="Actual")[0]
            check_period_flags(actual_period,"Actual")
            if actual_period.name!=period.name:
                frappe.throw(_("Invoice actual and commitment rules resolve to different periods. Review the Budget Period Resolution Rules."))
    for (_row_name,scope,line),(row,amount) in by_row.items():
        # Same-period conversion is a decrease, not fresh budget consumption.
        for ledger,original,take in conversion_plan(doc,row,amount,reserved,dimension=(scope,line)):
            key=(original.project,original.budget_line,original.commitment_period)
            if key in grouped:grouped[key]-=take
    for (project,bl,period),amount in grouped.items():
        evaluate(doc.company,project,bl,date,amount,doc.doctype)
