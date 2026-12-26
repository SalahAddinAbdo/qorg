from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import flt
from .travel_finance import employee_costs


def sync_claim(claim,request):
    if not claim.meta.has_field("custom_cost_distributions"):
        frappe.throw(_("Expense Claim is missing the managed Cost Distribution table. Run the QOrg foundation migration first."))
    by_cost={row.name:(row,amount) for row,amount in employee_costs(request)}
    expenses={}
    for row in claim.expenses or []:
        key=row.get("qorg_travel_cost_row")
        if key not in by_cost or key in expenses:
            frappe.throw(_("Each travel claim row must have a unique source cost row."))
        expenses[key]=row
    claim.set("custom_cost_distributions",[])
    for key,expense in expenses.items():
        cost,approved=by_cost[key]
        actual=flt(expense.sanctioned_amount)
        if actual<0 or actual>approved+0.005:
            frappe.throw(_("Claim amount exceeds the approved employee cost."))
        if not actual:continue
        scale=actual/approved
        for funding in request.qorg_funding or []:
            if funding.cost_row!=key or funding.payment_responsibility=="Organization" or funding.settlement_method=="Direct Payment":continue
            base=flt(funding.base_amount*scale,2)
            if base<=0:continue
            claim.append("custom_cost_distributions",{
                "source_doctype":"Expense Claim","source_child_doctype":"Expense Claim Detail","source_row":expense.name,
                "source_key":f"Travel Request:{request.name}:Cost:{key}:Fund:{funding.name}","upstream_source_doctype":"Travel Request",
                "upstream_source_document":request.name,"upstream_source_row":key,"source_row_idx":expense.idx,
                "source_amount":actual,"source_base_amount":flt(actual*cost.qorg_exchange_rate,2),"source_description":expense.description,
                "distribution_source":"Transferred","project":funding.project or cost.qorg_project or request.qorg_project,
                "cost_center":funding.cost_center or cost.qorg_cost_center or request.get("cost_center"),"budget_line":funding.budget_line or cost.qorg_budget_line or request.qorg_budget_line,
                "funding_agreement":funding.funding_agreement or cost.qorg_funding_agreement or request.qorg_funding_agreement,
                "allocation_percentage":flt(base/(actual*cost.qorg_exchange_rate)*100,4),
                "allocated_amount":flt(funding.amount*scale,2),"base_amount":base,"currency":funding.currency,"exchange_rate":funding.exchange_rate,
            })
    return len(claim.custom_cost_distributions)
