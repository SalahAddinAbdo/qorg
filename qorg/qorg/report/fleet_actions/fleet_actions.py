import frappe
from qorg.qorg.enterprise_foundation.report_security import parent_condition
from frappe import _
from frappe.utils import getdate, nowdate
from qorg.qorg.employee_mobility.report_utils import add_multi, company_condition, donut, summary, values

def execute(filters=None):
 f=frappe._dict(filters or {});rows=[]
 rows.extend(_trip_rows(f));rows.extend(_incident_rows(f));rows.extend(_inspection_rows(f));rows.extend(_feedback_rows(f))
 selected=set(values(f.action_type));severities=set(values(f.severity));owners=set(values(f.owner_user));vehicles=set(values(f.vehicle));branches=set(values(f.branch))
 data=[]
 for row in rows:
  if selected and row.action_type not in selected:continue
  if severities and row.severity not in severities:continue
  if owners and row.owner_user not in owners:continue
  if vehicles and row.vehicle not in vehicles:continue
  if branches and row.branch not in branches:continue
  if f.due_status and row.due_status!=f.due_status:continue
  data.append(row)
 data.sort(key=lambda x:(x.due_status!="Overdue",x.due_date or "9999-12-31",x.action_type))
 full=[{"label":_("Source"),"fieldname":"source_name","fieldtype":"Dynamic Link","options":"source_doctype","width":145},{"label":_("Action Type"),"fieldname":"action_type","width":105},{"label":_("Vehicle"),"fieldname":"vehicle","fieldtype":"Link","options":"Vehicle","width":135},{"label":_("Branch"),"fieldname":"branch","width":110},{"label":_("Severity"),"fieldname":"severity","width":90},{"label":_("Owner"),"fieldname":"owner_user","fieldtype":"Link","options":"User","width":145},{"label":_("Due Date"),"fieldname":"due_date","fieldtype":"Date","width":100},{"label":_("Due Status"),"fieldname":"due_status","width":95},{"label":_("Description"),"fieldname":"description","width":240},{"fieldname":"source_doctype","hidden":1}]
 cols=full if f.view=="Full" else full[:9]
 chart=donut(["Open","Overdue","Completed"],[sum(x.due_status==s for x in data) for s in ("Open","Overdue","Completed")],"Actions")
 return cols,data,None,chart,[summary("Open",sum(x.due_status=="Open" for x in data),"Orange"),summary("Overdue",sum(x.due_status=="Overdue" for x in data),"Red"),summary("Critical",sum(x.severity=="Critical" for x in data),"Red")]

def _allowed(alias,f,p):return company_condition(alias,f,p,"Vehicle Trip")
def _due(status,date):
 if status=="Completed":return "Completed"
 return "Overdue" if date and getdate(date)<getdate(nowdate()) else "Open"
def _trip_rows(f):
 p={};c=[_allowed("t",f,p),"t.docstatus<2","t.trip_status!='Closed'"]
 data=frappe.db.sql(f"select t.name,t.vehicle,vr.branch,t.planned_return due_date,t.custom_current_responsible_user owner_user,t.trip_status from `tabVehicle Trip` t left join `tabVehicle Request` vr on vr.name=t.vehicle_request where {' and '.join(c)}",p,as_dict=True)
 return [frappe._dict(source_doctype="Vehicle Trip",source_name=x.name,action_type="Trip",vehicle=x.vehicle,branch=x.branch,severity="Medium",owner_user=x.owner_user,due_date=x.due_date,due_status=_due("Open",x.due_date),description=x.trip_status) for x in data]
def _incident_rows(f):
 p={};c=[_allowed("t",f,p),"inc.action_required=1"]
 data=frappe.db.sql(f"select inc.name,inc.parent trip,t.vehicle,vr.branch,inc.severity,inc.task,inc.incident_datetime,inc.description from `tabTrip Incident` inc join `tabVehicle Trip` t on t.name=inc.parent left join `tabVehicle Request` vr on vr.name=t.vehicle_request where {' and '.join(c)}",p,as_dict=True)
 return [frappe._dict(source_doctype="Vehicle Trip",source_name=x.trip,action_type="Incident",vehicle=x.vehicle,branch=x.branch,severity=x.severity,owner_user=None,due_date=None,due_status="Completed" if x.task else "Open",description=x.description) for x in data]
def _inspection_rows(f):
 p={};c=[_allowed("t",f,p),parent_condition("Vehicle Inspection","ins",p),"ins.docstatus=1","ins.result in ('Unsafe','Conditional')"]
 data=frappe.db.sql(f"select ins.name,ins.vehicle,vr.branch,ins.result,ins.custom_current_responsible_user owner_user,ins.inspection_date from `tabVehicle Inspection` ins left join `tabVehicle Trip` t on t.name=ins.vehicle_trip left join `tabVehicle Request` vr on vr.name=t.vehicle_request where {' and '.join(c)}",p,as_dict=True)
 return [frappe._dict(source_doctype="Vehicle Inspection",source_name=x.name,action_type="Inspection",vehicle=x.vehicle,branch=x.branch,severity="Critical" if x.result=="Unsafe" else "High",owner_user=x.owner_user,due_date=x.inspection_date,due_status="Open",description=x.result) for x in data]
def _feedback_rows(f):
 p={};c=[_allowed("t",f,p),parent_condition("Trip Feedback","fb",p),"fb.docstatus=1","fb.follow_up_required=1","fb.follow_up_status='Open'","fb.driver_rating>0","t.docstatus=1","t.trip_status='Closed'"]
 data=frappe.db.sql(f"select fb.name,fb.vehicle,vr.branch,fb.custom_current_responsible_user owner_user,fb.feedback_date,fb.safety_incident,fb.overall_rating from `tabTrip Feedback` fb join `tabVehicle Trip` t on t.name=fb.vehicle_trip left join `tabVehicle Request` vr on vr.name=t.vehicle_request where {' and '.join(c)}",p,as_dict=True)
 return [frappe._dict(source_doctype="Trip Feedback",source_name=x.name,action_type="Feedback",vehicle=x.vehicle,branch=x.branch,severity="Critical" if x.safety_incident else "Medium",owner_user=x.owner_user,due_date=x.feedback_date,due_status="Open",description=_("Rating {0}").format(x.overall_rating)) for x in data]
