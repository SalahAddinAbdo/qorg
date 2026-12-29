from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import flt
from .travel_finance import employee_costs


def sync_claim(claim,request):
    if not claim.meta.has_field("custom_cost_distributions"):
        frappe.throw(_("Expense Claim is missing the managed Cost Distribution table. Run the foundation migration first."))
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
        from qorg.qorg.cost_distribution.inheritance import ensure_source_key
        source_key=ensure_source_key(expense)
        rate=flt(claim.exchange_rate)
        if rate<=0:
            frappe.throw(_("Expense Claim requires a positive exchange rate."))
        sources=[r for r in request.qorg_funding or [] if r.cost_row==key
                 and r.payment_responsibility!="Organization" and r.settlement_method!="Direct Payment"
                 and flt(r.base_amount)>0]
        total=sum(flt(r.base_amount) for r in sources)
        if not total:
            continue
        if actual*flt(cost.qorg_exchange_rate)>total+0.01 and approved*flt(cost.qorg_exchange_rate)>total+0.01:
            frappe.throw(_("Employee funding does not cover the claim for cost row {0}. Review the Travel Request.").format(cost.idx))
        amount_left=actual
        base_total=flt(actual*rate,expense.precision("base_sanctioned_amount"))
        base_left=base_total
        percent_left=100
        for index,funding in enumerate(sources):
            last=index==len(sources)-1
            share=flt(funding.base_amount)/total
            allocated=amount_left if last else flt(actual*share,expense.precision("sanctioned_amount"))
            base=base_left if last else flt(base_total*share,expense.precision("base_sanctioned_amount"))
            percentage=percent_left if last else flt(share*100,4)
            if allocated<=0 or base<=0:
                frappe.throw(_("A funding share is too small for the claim currency precision. Review the distribution."))
            amount_left-=allocated
            base_left-=base
            percent_left-=percentage
            claim.append("custom_cost_distributions",{
                "source_doctype":"Expense Claim","source_child_doctype":"Expense Claim Detail","source_row":expense.name,
                "source_key":source_key,"upstream_source_doctype":"Travel Request",
                "upstream_source_document":request.name,"upstream_source_row":key,"source_row_idx":expense.idx,
                "source_amount":actual,"source_base_amount":base_total,"source_description":expense.description,
                "distribution_source":"Transferred","project":funding.project or cost.qorg_project or request.qorg_project,
                "cost_center":funding.cost_center or cost.qorg_cost_center or request.get("cost_center"),"budget_line":funding.budget_line or cost.qorg_budget_line or request.qorg_budget_line,
                "funding_agreement":funding.funding_agreement or cost.qorg_funding_agreement or request.qorg_funding_agreement,
                "allocation_percentage":percentage,
                "allocated_amount":allocated,"base_amount":base,"currency":claim.currency,"exchange_rate":rate,
            })
    if claim.meta.has_field("custom_distribution_status"):
        claim.custom_distribution_status="Transferred" if claim.custom_cost_distributions else "Not Required"
    return len(claim.custom_cost_distributions)
