from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import flt

def sync_claim(claim,request):
    if not claim.meta.has_field("custom_cost_distributions"):
        frappe.throw(_("Expense Claim is missing the managed Cost Distribution table. Run the QOrg foundation migration first."))
    by_cost={row.name:row for row in request.costings or []}
    expense_by_signature={}
    for row in claim.expenses or []:
        signature=(row.expense_type,flt(row.sanctioned_amount),row.project,row.cost_center,row.qorg_budget_line,row.qorg_funding_agreement)
        expense_by_signature.setdefault(signature,[]).append(row)
    claim.set("custom_cost_distributions",[])
    allocated={}
    for funding in request.qorg_funding or []:
        cost=by_cost.get(funding.cost_row)
        if not cost or cost.qorg_currency!=claim.currency:continue
        signature=(cost.expense_type,flt(cost.qorg_approved_amount),cost.qorg_project or request.qorg_project,cost.qorg_cost_center or request.get("cost_center"),cost.qorg_budget_line or request.qorg_budget_line,cost.qorg_funding_agreement or request.qorg_funding_agreement)
        candidates=expense_by_signature.get(signature) or []
        if not candidates:frappe.throw(_("No Expense Claim row matches Travel Cost row {0} for distribution.").format(cost.idx))
        expense=candidates[0];base=flt(funding.base_amount)
        if allocated.get(cost.name,0)+base>flt(cost.qorg_base_approved)+0.01:frappe.throw(_("Cost Distribution exceeds approved amount for Travel Cost row {0}.").format(cost.idx))
        allocated[cost.name]=allocated.get(cost.name,0)+base
        claim.append("custom_cost_distributions",{
            "source_doctype":"Expense Claim","source_child_doctype":"Expense Claim Detail","source_row":expense.name,
            "source_key":f"Travel Request:{request.name}:Cost:{cost.name}:Fund:{funding.name}","upstream_source_doctype":"Travel Request",
            "upstream_source_document":request.name,"upstream_source_row":cost.name,"source_row_idx":expense.idx,
            "source_amount":cost.qorg_approved_amount,"source_base_amount":cost.qorg_base_approved,"source_description":expense.description,
            "distribution_source":"Transferred","project":funding.project or cost.qorg_project or request.qorg_project,
            "cost_center":funding.cost_center or cost.qorg_cost_center or request.get("cost_center"),"budget_line":funding.budget_line or cost.qorg_budget_line,
            "funding_agreement":funding.funding_agreement or cost.qorg_funding_agreement,"allocation_percentage":funding.funding_percentage,
            "allocated_amount":funding.amount,"base_amount":funding.base_amount,"currency":funding.currency,"exchange_rate":funding.exchange_rate,
        })
    for cost in by_cost.values():
        distributed=flt(allocated.get(cost.name));approved=flt(cost.qorg_base_approved)
        if distributed>approved+0.01:frappe.throw(_("Distributed amount exceeds approved amount for Travel Cost row {0}.").format(cost.idx))
    return len(claim.custom_cost_distributions)
