from __future__ import annotations
import frappe
from qorg.qorg.enterprise_foundation.report_security import require_company, visible_companies, parent_condition, append_parent_scope
from frappe import _
from frappe.utils import flt

def execute_register(filters=None, fixed_type=None):
    filters=frappe._dict(filters or {})
    if fixed_type:
        filters["accrual_type"] = fixed_type
    conditions=["a.docstatus < 2"]
    values={}
    companies=visible_companies([filters.company] if filters.get("company") else None)
    conditions.append(parent_condition("Service Allowance Accrual","a",values,{"company":["in",companies]}) if companies else "1=0")
    for field in ("company","accrual_type","operational_status","currency"):
        if filters.get(field): conditions.append(f"a.{field}=%({field})s");values[field]=filters[field]
    if filters.get("from_date"):conditions.append("a.posting_date >= %(from_date)s");values["from_date"]=filters.from_date
    if filters.get("to_date"):conditions.append("a.posting_date <= %(to_date)s");values["to_date"]=filters.to_date
    # Both dimension filters must match the same allocation row. A direct
    # line is a fallback only if no explicit allocation exists.
    dimensions = [field for field in ("project", "funding_agreement") if filters.get(field)]
    scope = "d.parenttype='Service Allowance Accrual' and d.parentfield='cost_distributions' and d.parent=a.name and d.source_row=l.name"
    match = " and ".join(f"d.{field}=%({field})s" for field in dimensions)
    direct = " and ".join(f"l.{field}=%({field})s" for field in dimensions)
    for field in dimensions:
        values[field] = filters[field]
    if dimensions:
        conditions.append(f"(exists(select 1 from `tabCost Distribution Row` d where {scope} and {match}) or (not exists(select 1 from `tabCost Distribution Row` d where {scope}) and {direct}))")
    allocation = (f",(select sum(d.allocated_amount) from `tabCost Distribution Row` d where {scope} and {match}) scoped_allocated_amount" if dimensions else "")
    rows=frappe.db.sql(f"""select a.name accrual,a.posting_date,a.accrual_type,a.operational_status,a.company,a.currency,l.idx,l.beneficiary_name payee_name,l.external_person,l.supplier,l.employee,l.site,l.service_item,l.project,l.cost_center,l.budget_line,l.funding_agreement,l.gross_amount,l.deduction,l.tax_withheld,l.net_payable,l.eligibility_status,a.journal_entry,a.payment_status{allocation} from `tabService Allowance Accrual` a join `tabService Allowance Line` l on l.parent=a.name and l.parenttype='Service Allowance Accrual' and l.parentfield='lines' where {' and '.join(conditions)} and l.include=1 order by a.posting_date desc,a.name desc,l.idx""",values,as_dict=True)
    columns=[
      {"fieldname":"accrual","label":_("Accrual"),"fieldtype":"Link","options":"Service Allowance Accrual","width":170},
      {"fieldname":"payee_name","label":_("Payee / Beneficiary"),"fieldtype":"Data","width":200},
      {"fieldname":"posting_date","label":_("Posting Date"),"fieldtype":"Date","width":105},
      {"fieldname":"accrual_type","label":_("Accrual Type"),"fieldtype":"Link","options":"Service and Allowance Type","width":155},
      {"fieldname":"site","label":_("Site"),"fieldtype":"Data","width":150},
      {"fieldname":"project","label":_("Project"),"fieldtype":"Link","options":"Project","width":150},
      {"fieldname":"budget_line","label":_("Budget Line"),"fieldtype":"Link","options":"Budget Line","width":150},
      {"fieldname":"funding_agreement","label":_("Funding Agreement"),"fieldtype":"Link","options":"Funding Agreement","width":150},
      {"fieldname":"currency","label":_("Currency"),"fieldtype":"Link","options":"Currency","width":90},
      {"fieldname":"gross_amount","label":_("Gross Amount"),"fieldtype":"Currency","options":"currency","width":120},
      {"fieldname":"deduction","label":_("Deductions"),"fieldtype":"Currency","options":"currency","width":110},
      {"fieldname":"tax_withheld","label":_("Tax Withheld"),"fieldtype":"Currency","options":"currency","width":110},
      {"fieldname":"net_payable","label":_("Net Payable"),"fieldtype":"Currency","options":"currency","width":120},
      {"fieldname":"eligibility_status","label":_("Eligibility"),"fieldtype":"Data","width":110},
      {"fieldname":"operational_status","label":_("Status"),"fieldtype":"Data","width":130},
      {"fieldname":"journal_entry","label":_("Journal Entry"),"fieldtype":"Link","options":"Journal Entry","width":160},
      {"fieldname":"payment_status","label":_("Payment Status"),"fieldtype":"Data","width":120},
    ]
    if dimensions:
        columns.append({"fieldname":"scoped_allocated_amount","label":_("Matching Allocation Amount"),"fieldtype":"Currency","options":"currency","width":155})
        return columns,rows,_("Payee amounts are full line amounts, not the selected project or funding share. Matching Allocation Amount is the recorded distribution only; blank means no explicit allocation."),None,[{"label":_("Payee Lines"),"value":len(rows),"datatype":"Int"}],1
    currencies={x.get("currency") for x in rows}
    if len(currencies)>1 or None in currencies or "" in currencies:
        return columns,rows,_("Select one currency or review the individual lines; totals are not combined across currencies."),None,[{"label":_("Payee Lines"),"value":len(rows),"datatype":"Int"}],1
    total=flt(sum(flt(x.net_payable) for x in rows)); posted=flt(sum(flt(x.net_payable) for x in rows if x.operational_status in ("Posted","Partially Paid","Paid")));unposted=total-posted
    summary=[{"label":_("Net Payable"),"value":total,"indicator":"Blue","datatype":"Currency","currency":next(iter(currencies),None)},{"label":_("Posted"),"value":posted,"indicator":"Green","datatype":"Currency","currency":next(iter(currencies),None)},{"label":_("Pending Posting"),"value":unposted,"indicator":"Orange","datatype":"Currency","currency":next(iter(currencies),None)},{"label":_("Payee Lines"),"value":len(rows),"indicator":"Blue","datatype":"Int"}]
    chart={"data":{"labels":[_("Posted"),_("Pending Posting")],"datasets":[{"name":_("Amount"),"values":[posted,unposted]}]},"type":"donut"} if total else None
    return columns,rows,None,chart,summary,1
