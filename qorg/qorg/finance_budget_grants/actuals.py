from __future__ import annotations
import frappe
from frappe.utils import flt


def get_posted_actual(project=None,budget_line=None,company=None,from_date=None,to_date=None):
    # A Budget Line's approved amount is in line currency. Actual GL is company currency.
    if budget_line:
        from qorg.qorg.finance_period_control.actuals import actual_for_line
        from qorg.qorg.finance_period_control.currency_basis import line_rate
        line=frappe.get_doc("Budget Line",budget_line)
        if project and project!=line.project:frappe.throw("Budget Line does not belong to Project")
        actual_company=frappe.db.get_value("Project",line.project,"company")
        if company and company!=actual_company:frappe.throw("Budget Line does not belong to Company")
        currency=frappe.get_cached_value("Company",actual_company,"default_currency")
        actual=actual_for_line(actual_company,budget_line,from_date or "1900-01-01",to_date or frappe.utils.today())
        return actual/line_rate(line,currency)
    # Project-level actual uses expense accounts, not a net of all journal legs.
    filters=["gl.is_cancelled = 0","gl.docstatus = 1","a.root_type = 'Expense'"]
    values={}
    for key,value in (("project",project),("company",company)):
        if value:filters.append(f"gl.{key} = %({key})s");values[key]=value
    if from_date:filters.append("gl.posting_date >= %(from_date)s");values["from_date"]=from_date
    if to_date:filters.append("gl.posting_date <= %(to_date)s");values["to_date"]=to_date
    return flt(frappe.db.sql(f"select coalesce(sum(gl.debit-gl.credit),0) from `tabGL Entry` gl join `tabAccount` a on a.name=gl.account where {' and '.join(filters)}",values)[0][0])
