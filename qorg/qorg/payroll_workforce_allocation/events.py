import frappe
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
from frappe import _

def _enabled(company):
    return bool(frappe.utils.cint(get_company_effective_setting(
        "enable_payroll_allocation", company, default=0,
    )))
def _set(doctype,name,values):
    meta=frappe.get_meta(doctype)
    for field,value in values.items():
        if meta.has_field(field): frappe.db.set_value(doctype,name,field,value,update_modified=False)
def validate_payroll_entry(doc,method=None):
    if not _enabled(doc.company): return
    if doc.meta.has_field("custom_payroll_preflight_status") and not doc.custom_payroll_preflight_status: doc.custom_payroll_preflight_status="Not Run"
    if doc.meta.has_field("custom_payroll_allocation_status") and not doc.custom_payroll_allocation_status: doc.custom_payroll_allocation_status="Pending"
def salary_slip_on_submit(doc,method=None):
    _set("Salary Slip",doc.name,{"custom_payroll_allocation_status":"Pending" if _enabled(doc.company) else "Not Required"})
def _active_runs(payroll_entry=None,salary_slip=None):
    if not frappe.db.exists("DocType","Payroll Allocation Run"):return []
    filters={"docstatus":1,"status":["not in",["Reversed","Cancelled"]]}
    if payroll_entry:filters["payroll_entry"]=payroll_entry
    if salary_slip:
        names=frappe.get_all("Payroll Allocation Result",filters={"salary_slip":salary_slip,"parenttype":"Payroll Allocation Run"},pluck="parent")
        if not names:return []
        filters["name"]=["in",names]
    return frappe.get_all("Payroll Allocation Run",filters=filters,pluck="name")

def salary_slip_on_cancel(doc,method=None):
    if _active_runs(salary_slip=doc.name):
        frappe.throw(_("Cancel or reverse the linked Payroll Allocation Run before cancelling this Salary Slip."))

def payroll_entry_before_cancel(doc,method=None):
    if _active_runs(payroll_entry=doc.name):
        frappe.throw(_("Cancel or reverse the linked Payroll Allocation Run before cancelling Payroll Entry."))

def update_source_status(run,status):
    _set("Payroll Entry",run.payroll_entry,{"custom_payroll_allocation_status":status,"custom_payroll_allocation_run":run.name})
    for slip in frappe.get_all("Salary Slip",filters={"payroll_entry":run.payroll_entry,"docstatus":1},pluck="name"):
        _set("Salary Slip",slip,{"custom_payroll_allocation_status":status,"custom_payroll_allocation_run":run.name})
