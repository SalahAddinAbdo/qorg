import frappe
from frappe.utils import flt

ASSET_TYPES=("Fixed Asset","Capital Work in Progress","Stock","Stock Received But Not Billed")


def account_clause(basis):
    asset="a.root_type='Asset' and a.account_type in ('Fixed Asset','Capital Work in Progress','Stock','Stock Received But Not Billed')"
    expense="a.root_type='Expense'"
    if basis=="Asset Acquisition":return asset
    if basis=="Expense and Asset Acquisition":return f"(({expense} and coalesce(a.account_type,'')!='Depreciation') or ({asset}))"
    return expense


def _in_clause(field, values, params):
    if not values:return None
    params.extend(values)
    return f"{field} in ({', '.join(['%s'] * len(values))})"


def actual_for_line(company,budget_line,from_date,to_date,basis=None):
    basis=basis or frappe.db.get_value("Budget Line",budget_line,"recognition_basis") or "Expense Only"
    from qorg.qorg.finance_period_control.account_policy import account_selection
    selection=account_selection(company,to_date,basis)
    params=[company,budget_line,from_date,to_date]
    conditions=[]
    include_clause=_in_clause("gl.account",selection["included"],params)
    exclude_clause=_in_clause("gl.account",selection["excluded"],params)
    if not selection["enabled"]:
        conditions.append(f"({selection['basis_clause']})")
    elif selection["mode"]=="Replace Recognition Basis":
        if not include_clause:return 0.0
        conditions.append(f"({include_clause})")
    else:
        conditions.append(f"(({selection['basis_clause']})" + (f" or ({include_clause})" if include_clause else "") + ")")
    if exclude_clause:conditions.append(f"not ({exclude_clause})")
    query="""select coalesce(sum(gl.debit-gl.credit),0)
        from `tabGL Entry` gl inner join `tabAccount` a on a.name=gl.account
        where gl.is_cancelled=0 and gl.docstatus=1 and gl.company=%s
        and gl.budget_line=%s and gl.posting_date between %s and %s
        and """+" and ".join(conditions)
    return flt(frappe.db.sql(query,tuple(params))[0][0])
