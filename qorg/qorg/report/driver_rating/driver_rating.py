import frappe
from qorg.qorg.enterprise_foundation.report_security import parent_condition
from frappe import _
from qorg.qorg.employee_mobility.report_utils import add_multi,bar,company_condition,summary,validate_dates
def execute(filters=None):
 f=frappe._dict(filters or {});start,end=validate_dates(f);v={"from_date":start,"to_date":end,"minimum_sample":int(f.minimum_sample or 1)};c=[company_condition("vt",f,v,"Vehicle Trip"),parent_condition("Trip Feedback","fb",v),"fb.docstatus=1","fb.feedback_date between %(from_date)s and %(to_date)s"]
 add_multi(c,v,"vr.branch","branches",f.branch);add_multi(c,v,"fb.driver","drivers",f.driver)
 data=frappe.db.sql(f"""select fb.driver,e.employee_name,count(*) feedback_count,avg(fb.overall_rating) average_rating,sum(fb.safety_incident) safety_incidents,sum(fb.follow_up_required) follow_up from `tabTrip Feedback` fb left join `tabEmployee` e on e.name=fb.driver left join `tabVehicle Trip` vt on vt.name=fb.vehicle_trip left join `tabVehicle Request` vr on vr.name=vt.vehicle_request where {' and '.join(c)} group by fb.driver,e.employee_name having count(*) >= %(minimum_sample)s order by average_rating asc""",v,as_dict=True)
 full=[{"label":_("Driver"),"fieldname":"driver","fieldtype":"Link","options":"Employee","width":140},{"label":_("Driver Name"),"fieldname":"employee_name","width":180},{"label":_("Feedback"),"fieldname":"feedback_count","fieldtype":"Int","width":90},{"label":_("Average Rating"),"fieldname":"average_rating","fieldtype":"Float","width":120},{"label":_("Safety Incidents"),"fieldname":"safety_incidents","fieldtype":"Int","width":120},{"label":_("Follow-up"),"fieldname":"follow_up","fieldtype":"Int","width":90}]
 cols=full if f.view=="Full" else full[:5]
 chart=bar([x.employee_name or x.driver for x in data[:10]],[float(x.average_rating or 0) for x in data[:10]],"Average Rating")
 return cols,data,None,chart,[summary("Drivers",len(data)),summary("Safety Incidents",sum(x.safety_incidents or 0 for x in data),"Red"),summary("Follow-up",sum(x.follow_up or 0 for x in data),"Orange")]
