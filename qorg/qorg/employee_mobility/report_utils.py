from __future__ import annotations
import json
import frappe
from frappe import _
from qorg.qorg.enterprise_foundation.report_security import visible_companies,parent_condition
from frappe.utils import date_diff,getdate
MAX_RANGE_DAYS=366
PRIVILEGED={"System Manager","HR Manager","Accounts Manager","Fleet Manager"}
def values(value):
 if value in (None,"",[]):return []
 if isinstance(value,(list,tuple)):return [x for x in value if x]
 if isinstance(value,str):
  try:
   decoded=json.loads(value)
   if isinstance(decoded,list):return [x for x in decoded if x]
  except Exception:pass
  return [x.strip() for x in value.split(",") if x.strip()]
 return [value]
def validate_dates(filters,from_field="from_date",to_field="to_date"):
 start=getdate(filters.get(from_field));end=getdate(filters.get(to_field))
 if end<start:frappe.throw(_("To Date cannot be before From Date."))
 if date_diff(end,start)>MAX_RANGE_DAYS:frappe.throw(_("Date range cannot exceed {0} days.").format(MAX_RANGE_DAYS))
 return start,end
def allowed_companies(user=None):
 # Report scope is always evaluated for the active session.
 if user and user!=frappe.session.user:
  frappe.throw(_("Report permissions must be evaluated for the current user."),frappe.PermissionError)
 return visible_companies()
def add_multi(conditions,params,column,key,raw):
 selected=values(raw)
 if selected:params[key]=tuple(selected);conditions.append(f"{column} in %({key})s")
 return selected
def company_condition(alias,filters,params,doctype=None):
 selected=visible_companies(values(filters.get("company")))
 if not selected:return "1=0"
 params["companies"]=tuple(selected)
 condition=f"{alias}.company in %(companies)s"
 if doctype:
  condition+=" and "+parent_condition(doctype,alias,params,{"company":["in",selected]})
 return condition
def summary(label,value,indicator="Blue",datatype=None,currency=None):
 row={"label":_(label),"value":value,"indicator":indicator}
 if datatype:row["datatype"]=datatype
 if currency:row["currency"]=currency
 return row
def donut(labels,values_,name="Records"):
 return {"data":{"labels":[_(x) for x in labels],"datasets":[{"name":_(name),"values":values_}]},"type":"donut"}
def bar(labels,values_,name="Records"):
 return {"data":{"labels":labels,"datasets":[{"name":_(name),"values":values_}]},"type":"bar"}
