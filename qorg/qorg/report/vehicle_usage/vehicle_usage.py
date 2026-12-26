import frappe
from frappe import _
from qorg.qorg.employee_mobility.report_utils import add_multi,bar,company_condition,summary,validate_dates
def execute(filters=None):
 f=frappe._dict(filters or {});start,end=validate_dates(f);v={"from_date":start,"to_date":end};c=[company_condition("t",f,v,"Vehicle Trip"),"t.docstatus=1","date(t.actual_departure) between %(from_date)s and %(to_date)s"]
 add_multi(c,v,"vr.branch","branches",f.branch);add_multi(c,v,"t.vehicle","vehicles",f.vehicle);add_multi(c,v,"v.qorg_vehicle_type","vehicle_types",f.vehicle_type)
 data=frappe.db.sql(f"""select t.vehicle,v.qorg_vehicle_type vehicle_type,count(*) trips,sum(t.distance) distance,sum(t.fuel_used) fuel_used,avg(t.fuel_efficiency) average_efficiency,sum(timestampdiff(minute,t.actual_departure,t.actual_return))/60 trip_hours from `tabVehicle Trip` t left join `tabVehicle` v on v.name=t.vehicle left join `tabVehicle Request` vr on vr.name=t.vehicle_request where {' and '.join(c)} group by t.vehicle,v.qorg_vehicle_type order by distance desc""",v,as_dict=True)
 cols=[{"label":_("Vehicle"),"fieldname":"vehicle","fieldtype":"Link","options":"Vehicle","width":150},{"label":_("Vehicle Type"),"fieldname":"vehicle_type","width":120},{"label":_("Trips"),"fieldname":"trips","fieldtype":"Int","width":80},{"label":_("Distance"),"fieldname":"distance","fieldtype":"Int","width":100},{"label":_("Fuel Used"),"fieldname":"fuel_used","fieldtype":"Float","width":100},{"label":_("Efficiency"),"fieldname":"average_efficiency","fieldtype":"Float","width":100},{"label":_("Trip Hours"),"fieldname":"trip_hours","fieldtype":"Float","width":100}]
 chart=bar([x.vehicle for x in data[:10]],[x.distance or 0 for x in data[:10]],"Distance")
 return cols,data,None,chart,[summary("Vehicles",len(data)),summary("Trips",sum(x.trips or 0 for x in data)),summary("Distance",sum(x.distance or 0 for x in data),"Green"),summary("Trip Hours",sum(x.trip_hours or 0 for x in data),"Orange")]
