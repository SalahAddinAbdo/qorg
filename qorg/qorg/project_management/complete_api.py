"""Permission-aware payloads consumed by QOrg Frappe UI islands."""
from __future__ import annotations
from collections import defaultdict
import frappe
from frappe.utils import flt
from .insights_api import _require_project_read, get_project_finance_summary
from .overview_api import get_project_operational_summary
from .employee_insights import _require as _require_employee, get_employee_project_insights

def _read(dt): return bool(frappe.db.exists("DocType",dt) and frappe.has_permission(dt,"read"))
def _fieldset(dt): return {"name","creation","modified","docstatus","parent","parenttype","parentfield"}|{f.fieldname for f in frappe.get_meta(dt).fields}
def _fields(dt,names):
    present=_fieldset(dt); return [x for x in names if x in present]
def _rows(dt,filters,fields,order="modified desc",limit=5000):
    if not _read(dt): return []
    return frappe.get_list(dt,filters=filters,fields=_fields(dt,fields),order_by=order,limit_page_length=limit)

def _authorized_child_rows(child,parent_dt,parent_names,fields,extra_filters=None,limit=10000):
    if not parent_names or not frappe.db.exists("DocType",child): return []
    allowed={name for name in parent_names if frappe.has_permission(parent_dt,"read",name)}
    if not allowed: return []
    filters={"parent":["in",list(allowed)],"parenttype":parent_dt}
    filters.update(extra_filters or {})
    return frappe.get_all(child,filters=filters,fields=_fields(child,["parent",*fields]),limit_page_length=limit)

@frappe.whitelist()
def get_project_complete_overview(project):
    _require_project_read(project)
    return {"operations":get_project_operational_summary(project),"finance":get_project_finance_summary(project)}

@frappe.whitelist()
def get_project_finance_workspace(project):
    _require_project_read(project)
    result=get_project_finance_summary(project)
    lines=result.get("budget_lines") or []; line_names=[x.name for x in lines]
    result.update({"periods":[],"funding_agreements":[],"funding_sources":[],"commitments":[],"actuals":[],"charts":{"by_currency":[]}})
    result["periods"]=_authorized_child_rows("Budget Period Allocation","Budget Line",line_names,["budget_period","allocated_amount","currency","effective_from","effective_to"])
    if _read("Funding Agreement"):
        result["funding_agreements"]=_rows("Funding Agreement",{"project":project},["name","agreement_title","donor","status","agreement_currency","agreement_amount","base_amount","start_date","end_date"])
    result["funding_sources"]=_authorized_child_rows("Project Funding Source","Project",[project],["donor","is_primary_donor","funding_status","donor_currency","approved_amount_donor_currency","project_currency","approved_amount_project_currency","contribution_percentage","funding_agreement","funding_start_date","funding_end_date"])
    if _read("Commitment Ledger"):
        result["commitments"]=_rows("Commitment Ledger",{"project":project,"docstatus":1},["name","budget_line","budget_period","procurement_process","material_request","currency","requested","reserved","ordered","contracted","accepted","invoiced","paid","open_commitment","available_balance","lifecycle_status","last_lifecycle_date","last_reference_doctype","last_reference_name"])
    if _read("GL Entry"):
        result["actuals"]=_rows("GL Entry",{"project":project,"is_cancelled":0},["name","posting_date","account","voucher_type","voucher_no","debit","credit","debit_in_account_currency","credit_in_account_currency","account_currency","cost_center","remarks"],"posting_date desc, creation desc",10000)
    charts=defaultdict(lambda:{"budget":0.0,"commitment":0.0,"actual":0.0})
    for x in lines:
        c=x.get("base_currency") or x.get("currency") or ""; charts[c]["budget"]+=flt(x.get("base_amount") if x.get("base_currency") else x.get("line_cost"))
    for x in result["commitments"]: charts[x.get("currency") or ""]["commitment"]+=flt(x.get("open_commitment"))
    company=frappe.db.get_value("Project",project,"company"); company_currency=frappe.get_cached_value("Company",company,"default_currency") if company else ""
    for x in result["actuals"]: charts[company_currency]["actual"]+=flt(x.get("debit"))-flt(x.get("credit"))
    result["charts"]["by_currency"]=[{"currency":c,**values} for c,values in sorted(charts.items())]
    return result

@frappe.whitelist()
def get_employee_complete_workspace(employee):
    _require_employee(employee)
    result=get_employee_project_insights(employee); result.update({"funding_destinations":[],"timesheets":[],"effort":[],"effort_doctype":None})
    plans=result.get("funding_plans") or []; plan_names=[x.name for x in plans]
    destinations=_authorized_child_rows("Workforce Funding Destination","Workforce Funding Plan",plan_names,["project","allocation_percentage","cost_center","funding_agreement","budget_line","funding_type","effective_from","effective_to","is_default"])
    result["funding_destinations"]=[x for x in destinations if not x.get("project") or frappe.has_permission("Project","read",x.project)]
    if _read("Timesheet"):
        result["timesheets"]=_rows("Timesheet",{"employee":employee},["name","start_date","end_date","status","total_hours","total_billable_hours","docstatus"],"start_date desc",500)
    if _read("Monthly Effort Certification"):
        result["effort_doctype"]="Monthly Effort Certification"
        result["effort"]=_rows("Monthly Effort Certification",{"employee":employee},["name","status","start_date","end_date","total_compensated_hours","docstatus"],"start_date desc",500)
    return result
