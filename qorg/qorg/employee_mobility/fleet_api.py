import frappe
from frappe import _
from frappe.utils import now_datetime, nowdate
from qorg.qorg.employee_mobility.fleet_engine import vehicle_candidates, driver_candidates, calculate_trip

def _submitted(name):
 d=frappe.get_doc("Vehicle Trip",name);d.check_permission("write")
 if d.docstatus!=1:frappe.throw(_("Submit the Vehicle Trip first."))
 return d
@frappe.whitelist()
def get_allocation_options(name):
 d=frappe.get_doc("Vehicle Request",name);d.check_permission("read");return {"vehicles":[x.name for x in vehicle_candidates(d)],"drivers":[x.employee for x in driver_candidates(d)]}
@frappe.whitelist()
def assign_request(name,vehicle,driver):
 d=frappe.get_doc("Vehicle Request",name);d.check_permission("write");d.vehicle=vehicle;d.driver=driver;d.validate();d.save();return d.name
@frappe.whitelist()
def make_trip(name):
 r=frappe.get_doc("Vehicle Request",name);r.check_permission("read")
 if r.docstatus!=1 or not r.vehicle or not r.driver:frappe.throw(_("Submit and allocate the Vehicle Request first."))
 existing=frappe.db.exists("Vehicle Trip",{"vehicle_request":name,"docstatus":["<",2]})
 if existing:return existing
 d=frappe.get_doc({"doctype":"Vehicle Trip","vehicle_request":name,"travel_request":r.travel_request,"vehicle":r.vehicle,"driver":r.driver,"company":r.company,"project":r.project,"planned_departure":r.required_from,"planned_return":r.required_until,"opening_odometer":frappe.db.get_value("Vehicle",r.vehicle,"last_odometer") or 0})

 for row in r.route or []:d.append("route",{"sequence":row.sequence,"planned_departure":row.planned_departure,"origin":row.origin,"destination":row.destination,"planned_arrival":row.planned_arrival,"purpose":row.purpose,"contact_person":row.contact_person,"estimated_distance":row.estimated_distance,"waiting_minutes":row.waiting_minutes,"remarks":row.remarks})
 for row in r.passengers or []:d.append("passengers",{"passenger_type":row.passenger_type,"employee":row.employee,"external_person":row.external_person,"full_name":row.full_name,"organization":row.organization,"travel_role":row.travel_role,"mobile":row.mobile,"pickup_point":row.pickup_point,"dropoff_point":row.dropoff_point,"emergency_contact":row.emergency_contact,"remarks":row.remarks})
 d.insert();return d.name
@frappe.whitelist()
def start_trip(name):
 d=_submitted(name)
 if not d.pretrip_inspection:
  frappe.throw(_("A submitted Ready pre-trip inspection is required."))
 inspection=frappe.db.get_value("Vehicle Inspection",d.pretrip_inspection,["docstatus","result"],as_dict=True)
 if not inspection or inspection.docstatus!=1 or inspection.result!="Ready":
  frappe.throw(_("A submitted Ready pre-trip inspection is required."))
 frappe.db.set_value(d.doctype,d.name,{"actual_departure":now_datetime(),"trip_status":"In Progress","released_by":frappe.session.user,"accepted_on":now_datetime()});frappe.db.set_value("Vehicle",d.vehicle,"qorg_operational_status","In Trip")
@frappe.whitelist()
def return_trip(name,closing_odometer,closing_fuel=None,end_location=None):
 d=_submitted(name)
 closing_odometer=int(closing_odometer or 0)
 if closing_odometer<d.opening_odometer:frappe.throw(_("Closing Odometer cannot be less than Opening Odometer."))
 closing_fuel=frappe.utils.flt(closing_fuel)
 if closing_fuel<0:frappe.throw(_("Closing Fuel cannot be negative."))
 values={"actual_return":now_datetime(),"closing_odometer":closing_odometer,"closing_fuel":closing_fuel,"end_location":end_location,"trip_status":"Returned"}
 values["distance"]=closing_odometer-d.opening_odometer
 values["fuel_used"]=max(0,(d.opening_fuel or 0)+(d.fuel_added or 0)-closing_fuel)
 values["fuel_efficiency"]=values["distance"]/values["fuel_used"] if values["fuel_used"] else 0
 frappe.db.set_value(d.doctype,d.name,values,update_modified=True);return values
@frappe.whitelist()
def make_inspection(name,inspection_type):
 d=_submitted(name);field="pretrip_inspection" if inspection_type=="Pre-trip" else "posttrip_inspection";existing=d.get(field)
 if existing:return existing
 i=frappe.get_doc({"doctype":"Vehicle Inspection","vehicle":d.vehicle,"vehicle_trip":d.name,"inspection_type":inspection_type,"inspection_date":now_datetime(),"inspector":d.driver,"odometer":d.opening_odometer if inspection_type=="Pre-trip" else d.closing_odometer});i.insert();frappe.db.set_value(d.doctype,d.name,field,i.name);return i.name
@frappe.whitelist()
def make_log(name):
 d=_submitted(name)
 if d.vehicle_log:return d.vehicle_log
 if d.trip_status!="Returned" or not d.posttrip_inspection:frappe.throw(_("Return the trip and complete post-trip inspection first."))
 post=frappe.db.get_value("Vehicle Inspection",d.posttrip_inspection,["docstatus","result"],as_dict=True)
 if not post or post.docstatus!=1:frappe.throw(_("Submit the post-trip inspection first."))
 fuel=list(d.fuel_entries or [])
 if len(fuel)>1:frappe.throw(_("Vehicle Log supports one refuelling transaction. Keep multiple Trip Fuel rows linked to their Purchase Invoice or Payment Entry and create the Vehicle Log without combining their supplier or price details."))
 payload={"doctype":"Vehicle Log","license_plate":d.vehicle,"employee":d.driver,"date":d.actual_return.date(),"odometer":d.closing_odometer,"last_odometer":d.opening_odometer,"qorg_vehicle_trip":d.name,"qorg_project":d.project}
 if fuel:
  row=fuel[0];payload.update({"fuel_qty":row.quantity,"price":row.unit_price,"supplier":row.supplier,"invoice":row.invoice})
 log=frappe.get_doc(payload);log.insert();frappe.db.set_value(d.doctype,d.name,{"vehicle_log":log.name,"trip_status":"Closed"});refresh_vehicle_status(d.vehicle);return log.name

def refresh_vehicle_status(vehicle):
 if frappe.db.exists("Vehicle Trip",{"vehicle":vehicle,"docstatus":1,"trip_status":["in",["Ready","In Progress","Returned"]]}):status="In Trip"
 elif frappe.db.exists("Asset Repair",{"asset":frappe.db.get_value("Vehicle",vehicle,"qorg_asset"),"docstatus":["<",2],"repair_status":["!=","Completed"]}):status="Maintenance"
 elif frappe.db.exists("Asset Maintenance",{"asset_name":frappe.db.get_value("Vehicle",vehicle,"qorg_asset"),"docstatus":["<",2],"maintenance_status":["!=","Completed"]}):status="Maintenance"
 elif frappe.db.exists("Vehicle Request",{"vehicle":vehicle,"docstatus":1,"required_until":[">",now_datetime()]}):status="Allocated"
 else:status="Available"
 frappe.db.set_value("Vehicle",vehicle,"qorg_operational_status",status,update_modified=False);return status

@frappe.whitelist()
def make_repair(inspection):
 doc=frappe.get_doc("Vehicle Inspection",inspection);doc.check_permission("read")
 asset=frappe.db.get_value("Vehicle",doc.vehicle,"qorg_asset")
 if not asset:frappe.throw(_("Link the Vehicle to an Asset before creating Asset Repair."))
 existing=frappe.db.exists("Asset Repair",{"asset":asset,"description":["like",f"%{doc.name}%"],"docstatus":["<",2]})
 if existing:return existing
 repair=frappe.get_doc({"doctype":"Asset Repair","asset":asset,"failure_date":doc.inspection_date,"repair_status":"Pending","company":frappe.db.get_value("Asset",asset,"company"),"description":_("Created from vehicle inspection {0}.").format(doc.name)})
 repair.insert()
 for row in doc.items or []:
  if row.action_required or row.maintenance_required:frappe.db.set_value(row.doctype,row.name,"repair_reference",repair.name)
 frappe.db.set_value("Vehicle",doc.vehicle,"qorg_operational_status","Maintenance")
 return repair.name

@frappe.whitelist()
def get_feedback_template(template):
 source=frappe.get_doc("Feedback Template",template)
 source.check_permission("read")
 if not source.active:frappe.throw(_("Select an active Feedback Template."))
 return [{"category":row.category,"criterion":row.criterion,"weight":row.weight} for row in source.items]


@frappe.whitelist()
def get_inspection_template(template):
 source=frappe.get_doc("Inspection Template",template);source.check_permission("read")
 if not source.active:frappe.throw(_("Select an active Inspection Template."))
 return [{"inspection_area":r.inspection_area,"check_item":r.check_item,"condition":"Good","severity":r.severity,"action_required":0,"maintenance_required":0} for r in source.items]

@frappe.whitelist()
def make_maintenance(inspection):
 doc=frappe.get_doc("Vehicle Inspection",inspection);doc.check_permission("read");asset=frappe.db.get_value("Vehicle",doc.vehicle,"qorg_asset")
 if not asset:frappe.throw(_("Link the Vehicle to an Asset first."))
 existing=frappe.db.exists("Asset Maintenance",{"asset_name":asset,"docstatus":["<",2]})
 if existing:return existing
 team=frappe.db.get_single_value("Fleet Settings","maintenance_team")
 if not team:frappe.throw(_("Configure Asset Maintenance Team in Fleet Settings first."))
 maintenance=frappe.get_doc({"doctype":"Asset Maintenance","asset_name":asset,"maintenance_team":team,"company":frappe.db.get_value("Asset",asset,"company")})
 for row in doc.items or []:
  if row.maintenance_required:maintenance.append("asset_maintenance_tasks",{"maintenance_task":row.check_item,"maintenance_type":"Preventive Maintenance","periodicity":"Yearly","start_date":nowdate(),"assign_to":frappe.session.user})
 if not maintenance.asset_maintenance_tasks:frappe.throw(_("No periodic maintenance items were selected."))
 maintenance.insert();frappe.db.set_value("Vehicle",doc.vehicle,"qorg_operational_status","Maintenance");return maintenance.name

@frappe.whitelist()
def request_feedback(name):
 trip=frappe.get_doc("Vehicle Trip",name);trip.check_permission("write")
 if trip.trip_status!="Closed":frappe.throw(_("Close the Vehicle Trip before requesting feedback."))
 created=[]
 for row in trip.passengers or []:
  if not row.employee:continue
  existing=frappe.db.exists("Trip Feedback",{"vehicle_trip":trip.name,"reviewer":row.employee,"docstatus":["<",2]})
  if existing:continue
  feedback=frappe.get_doc({"doctype":"Trip Feedback","vehicle_trip":trip.name,"reviewer":row.employee,"vehicle":trip.vehicle,"driver":trip.driver,"feedback_date":nowdate(),"confidential":1})
  feedback.insert();created.append(feedback.name)
 return created

@frappe.whitelist()
def make_incident_actions(name):
 trip=frappe.get_doc("Vehicle Trip",name);trip.check_permission("write");created=[]
 for row in trip.incidents or []:
  if not row.action_required or row.task:continue
  task=frappe.get_doc({"doctype":"Task","subject":_("Trip Incident: {0}").format(row.incident_type),"project":trip.project,"description":row.description});task.insert();frappe.db.set_value(row.doctype,row.name,"task",task.name);created.append(task.name)
 return created
