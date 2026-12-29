import frappe
from frappe import _
from frappe.utils import now_datetime, nowdate, get_datetime, getdate, flt
from .settings import require_fleet_enabled
from .fleet_lifecycle import has_active_workflow, check_closed, check_ready, linked_inspection, validate_trip_source, guard_log, refresh_request_vehicle, validate_departure_window
from .fleet_engine import lock_resources, has_open_maintenance, _unsafe_vehicle
from qorg.qorg.employee_mobility.fleet_engine import vehicle_candidates, driver_candidates, calculate_trip

def _locked(doctype,name,permission="write"):
 d=frappe.get_doc(doctype,name);d.check_permission(permission)
 frappe.db.get_value(doctype,name,"name",for_update=True)
 d=frappe.get_doc(doctype,name);d.check_permission(permission)
 return d

def _submitted(name):
 d=_locked("Vehicle Trip",name);require_fleet_enabled(d.company)
 if d.docstatus!=1:frappe.throw(_("Submit the Vehicle Trip first."))
 return d
@frappe.whitelist()
def get_allocation_options(name):
 d=frappe.get_doc("Vehicle Request",name);d.check_permission("read");require_fleet_enabled(d.company)
 if frappe.session.user!="Administrator" and not set(frappe.get_roles()) & {"Fleet User","Fleet Manager","System Manager"}:frappe.throw(_("Fleet role required."),frappe.PermissionError)
 return {"vehicles":[x.name for x in vehicle_candidates(d)],"drivers":[x.employee for x in driver_candidates(d)]}
@frappe.whitelist(methods=["POST"])
def assign_request(name,vehicle,driver):
 d=_locked("Vehicle Request",name);require_fleet_enabled(d.company)
 if d.docstatus!=0 or (has_active_workflow(d.doctype) and d.workflow_state!="Fleet Assignment"):frappe.throw(_("Allocation requires Fleet Assignment workflow state."))
 if not set(frappe.get_roles()) & {"Fleet User","Fleet Manager","System Manager"} and frappe.session.user!="Administrator":frappe.throw(_("Fleet role required."),frappe.PermissionError)
 d.vehicle=vehicle;d.driver=driver;d.save();return d.name
@frappe.whitelist(methods=["POST"])
def make_trip(name):
 r=_locked("Vehicle Request",name);require_fleet_enabled(r.company)
 if r.docstatus!=1 or (has_active_workflow(r.doctype) and r.workflow_state not in ("Assigned","Trip Created")) or not r.vehicle or not r.driver:frappe.throw(_("Submit and allocate the Vehicle Request first."))
 existing=frappe.db.exists("Vehicle Trip",{"vehicle_request":name,"docstatus":["<",2]})
 if existing:frappe.get_doc("Vehicle Trip",existing).check_permission("read");return existing
 d=frappe.get_doc({"doctype":"Vehicle Trip","vehicle_request":name,"travel_request":r.travel_request,"vehicle":r.vehicle,"driver":r.driver,"company":r.company,"project":r.project,"planned_departure":r.required_from,"planned_return":r.required_until,"opening_odometer":frappe.db.get_value("Vehicle",r.vehicle,"last_odometer") or 0})

 for row in r.route or []:d.append("route",{"sequence":row.sequence,"planned_departure":row.planned_departure,"origin":row.origin,"destination":row.destination,"planned_arrival":row.planned_arrival,"purpose":row.purpose,"contact_person":row.contact_person,"estimated_distance":row.estimated_distance,"waiting_minutes":row.waiting_minutes,"remarks":row.remarks})
 for row in r.passengers or []:d.append("passengers",{"passenger_type":row.passenger_type,"employee":row.employee,"external_person":row.external_person,"full_name":row.full_name,"organization":row.organization,"travel_role":row.travel_role,"mobile":row.mobile,"pickup_point":row.pickup_point,"dropoff_point":row.dropoff_point,"emergency_contact":row.emergency_contact,"remarks":row.remarks})
 d.insert();return d.name
@frappe.whitelist(methods=["POST"])
def start_trip(name):
 d=_submitted(name)
 if d.trip_status=="In Progress" and d.actual_departure:return d.name
 if (has_active_workflow(d.doctype) and d.workflow_state!="Ready") or d.trip_status!="Ready":frappe.throw(_("Trip must be Ready before departure."))
 request=check_ready(d)
 departure=now_datetime()
 validate_departure_window(d,request,departure)
 if frappe.db.exists("Vehicle Trip",{"name":["!=",d.name],"vehicle":d.vehicle,"docstatus":1,"trip_status":"In Progress"}) or frappe.db.exists("Vehicle Trip",{"name":["!=",d.name],"driver":d.driver,"docstatus":1,"trip_status":"In Progress"}):
  frappe.throw(_("Vehicle or driver is already on an active trip."))
 if flt(d.opening_odometer)!=flt(frappe.db.get_value("Vehicle",d.vehicle,"last_odometer")):frappe.throw(_("Opening odometer must equal the current vehicle reading."))
 frappe.db.set_value(d.doctype,d.name,{"actual_departure":departure,"trip_status":"In Progress","released_by":frappe.session.user,"accepted_on":departure});frappe.db.set_value("Vehicle",d.vehicle,"qorg_operational_status","In Trip");return d.name
@frappe.whitelist(methods=["POST"])
def return_trip(name,closing_odometer,closing_fuel=None,end_location=None):
 d=_submitted(name)
 if d.trip_status=="Returned":return {"trip_status":"Returned"}
 if d.trip_status!="In Progress" or (has_active_workflow(d.doctype) and d.workflow_state!="In Progress") or not d.actual_departure:frappe.throw(_("Only an active departed trip can be returned."))
 lock_resources(d.vehicle,d.driver)
 calculate_trip(d)
 if closing_odometer is None or closing_fuel is None:frappe.throw(_("Record closing odometer and fuel."))
 closing_odometer=int(closing_odometer)
 if closing_odometer<d.opening_odometer:frappe.throw(_("Closing Odometer cannot be less than Opening Odometer."))
 closing_fuel=frappe.utils.flt(closing_fuel)
 if closing_fuel<0 or closing_fuel>flt(d.opening_fuel)+flt(d.fuel_added):frappe.throw(_("Closing fuel is outside the recorded fuel balance."))
 if get_datetime(now_datetime())<get_datetime(d.actual_departure):frappe.throw(_("Return cannot precede departure."))
 values={"actual_return":now_datetime(),"closing_odometer":closing_odometer,"closing_fuel":closing_fuel,"end_location":end_location,"trip_status":"Returned"}
 values["distance"]=closing_odometer-d.opening_odometer
 values["fuel_used"]=max(0,(d.opening_fuel or 0)+(d.fuel_added or 0)-closing_fuel)
 values["fuel_efficiency"]=values["distance"]/values["fuel_used"] if values["fuel_used"] else 0
 frappe.db.set_value(d.doctype,d.name,values,update_modified=True);refresh_vehicle_status(d.vehicle);return values
@frappe.whitelist(methods=["POST"])
def make_inspection(name,inspection_type):
 d=_locked("Vehicle Trip",name);require_fleet_enabled(d.company)
 if inspection_type not in ("Pre-trip","Post-trip"):frappe.throw(_("Invalid trip inspection type."))
 if inspection_type=="Pre-trip" and (d.docstatus==2 or d.actual_departure):frappe.throw(_("Pre-trip inspection must precede departure."))
 if inspection_type=="Post-trip" and (d.docstatus!=1 or d.trip_status!="Returned"):frappe.throw(_("Post-trip inspection requires recorded return."))
 field="pretrip_inspection" if inspection_type=="Pre-trip" else "posttrip_inspection"
 existing=d.get(field)
 if existing and frappe.db.get_value("Vehicle Inspection",existing,"docstatus")!=2:
  old=frappe.get_doc("Vehicle Inspection",existing);old.check_permission("read")
  if old.docstatus==0 or old.result=="Ready" or inspection_type=="Post-trip":return existing
 i=frappe.get_doc({"doctype":"Vehicle Inspection","vehicle":d.vehicle,"vehicle_trip":d.name,"inspection_type":inspection_type,"inspection_date":now_datetime(),"inspector":d.driver,"odometer":d.opening_odometer if inspection_type=="Pre-trip" else d.closing_odometer})
 vehicle_type=frappe.db.get_value("Vehicle",d.vehicle,"qorg_vehicle_type")
 filters={"active":1,"inspection_type":inspection_type}
 templates=frappe.get_all("Inspection Template",filters={**filters,"vehicle_type":vehicle_type},pluck="name")
 if not templates:templates=frappe.get_all("Inspection Template",filters={**filters,"vehicle_type":["is","not set"]},pluck="name")
 if len(templates)!=1:frappe.throw(_("Configure one active inspection template for this vehicle and inspection type."))
 template=frappe.get_doc("Inspection Template",templates[0]);template.check_permission("read")
 i.inspection_template=template.name
 for row in template.items:i.append("items",{"inspection_area":row.inspection_area,"check_item":row.check_item,"severity":row.severity})
 i.insert();frappe.db.set_value(d.doctype,d.name,field,i.name);return i.name
@frappe.whitelist(methods=["POST"])
def make_log(name):
 d=_submitted(name)
 existing=frappe.db.get_value("Vehicle Log",{"qorg_vehicle_trip":d.name,"docstatus":["<",2]},"name",for_update=True)
 if existing:
  log=frappe.get_doc("Vehicle Log",existing);log.check_permission("read")
  if d.vehicle_log!=existing:frappe.db.set_value(d.doctype,d.name,"vehicle_log",existing)
  return existing
 if d.trip_status!="Returned":frappe.throw(_("Return the trip first."))
 linked_inspection(d,"Post-trip",required=bool(frappe.db.get_single_value("Fleet Settings","inspection_required")))
 fuel=[row for row in d.fuel_entries or [] if row.payment_method=="Employee Paid"]
 if len(fuel)>1:frappe.throw(_("Multiple employee-paid fuel rows require accounting review. Company-paid rows stay in their original accounting documents."))
 payload={"doctype":"Vehicle Log","license_plate":d.vehicle,"employee":d.driver,"date":getdate(d.actual_return),"odometer":d.closing_odometer,"last_odometer":d.opening_odometer,"qorg_vehicle_trip":d.name,"qorg_project":d.project}
 if fuel:
  row=fuel[0]
  if row.currency!=frappe.get_cached_value("Company",d.company,"default_currency"):frappe.throw(_("Employee-paid fuel in a foreign currency requires accounting review."))
  payload.update({"fuel_qty":row.quantity,"price":row.unit_price,"supplier":row.supplier,"invoice":row.invoice})
 log=frappe.get_doc(payload);log.insert();frappe.db.set_value(d.doctype,d.name,"vehicle_log",log.name);return log.name


def refresh_vehicle_status(vehicle):
 lock_resources(vehicle)
 current=frappe.db.get_value("Vehicle",vehicle,"qorg_operational_status")
 if current=="Out of Service":return current
 if frappe.db.exists("Vehicle Trip",{"vehicle":vehicle,"docstatus":1,"trip_status":["in",["In Progress","Returned"]]}):status="In Trip"
 elif has_open_maintenance(frappe.db.get_value("Vehicle",vehicle,"qorg_asset")) or _unsafe_vehicle(vehicle):status="Maintenance"
 elif frappe.db.sql("""select r.name from `tabVehicle Request` r
     where r.vehicle=%s and r.docstatus=1 and r.required_until>%s
     and not exists (select 1 from `tabVehicle Trip` t where t.vehicle_request=r.name and t.docstatus=1 and t.trip_status='Closed')
     limit 1""",(vehicle,now_datetime())):status="Allocated"
 else:status="Available"
 frappe.db.set_value("Vehicle",vehicle,"qorg_operational_status",status,update_modified=False);return status

@frappe.whitelist(methods=["POST"])
def make_repair(inspection):
 doc=_locked("Vehicle Inspection",inspection);require_fleet_enabled(frappe.db.get_value("Vehicle",doc.vehicle,"company"))
 if doc.docstatus!=1 or doc.result=="Ready":frappe.throw(_("Use a submitted inspection requiring action."))
 asset=frappe.db.get_value("Vehicle",doc.vehicle,"qorg_asset")
 if not asset:frappe.throw(_("Link the Vehicle to an Asset before creating Asset Repair."))
 if frappe.db.get_value("Asset",asset,"company")!=frappe.db.get_value("Vehicle",doc.vehicle,"company"):frappe.throw(_("Vehicle asset belongs to a different company."))
 existing=frappe.db.exists("Asset Repair",{"asset":asset,"description":["like",f"%{doc.name}%"],"docstatus":["<",2]})
 if existing:frappe.get_doc("Asset Repair",existing).check_permission("read");return existing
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
 return [{"inspection_area":r.inspection_area,"check_item":r.check_item,"condition":"","severity":r.severity,"action_required":0,"maintenance_required":0} for r in source.items]

@frappe.whitelist(methods=["POST"])
def make_maintenance(inspection):
 doc=_locked("Vehicle Inspection",inspection);require_fleet_enabled(frappe.db.get_value("Vehicle",doc.vehicle,"company"))
 if doc.docstatus!=1 or doc.result=="Ready":frappe.throw(_("Use a submitted inspection requiring action."))
 asset=frappe.db.get_value("Vehicle",doc.vehicle,"qorg_asset")
 if not asset:frappe.throw(_("Link the Vehicle to an Asset first."))
 if not frappe.db.get_single_value("Fleet Settings","periodic_maintenance"):frappe.throw(_("Periodic maintenance is disabled in Fleet Settings."))
 if frappe.db.get_value("Asset",asset,"company")!=frappe.db.get_value("Vehicle",doc.vehicle,"company"):frappe.throw(_("Vehicle asset belongs to a different company."))
 existing=frappe.db.exists("Asset Maintenance",{"asset_name":asset,"docstatus":["<",2]})
 if existing:frappe.get_doc("Asset Maintenance",existing).check_permission("read");return existing
 team=frappe.db.get_single_value("Fleet Settings","maintenance_team")
 if not team:frappe.throw(_("Configure Asset Maintenance Team in Fleet Settings first."))
 maintenance=frappe.get_doc({"doctype":"Asset Maintenance","asset_name":asset,"maintenance_team":team,"company":frappe.db.get_value("Asset",asset,"company")})
 for row in doc.items or []:
  if row.maintenance_required:maintenance.append("asset_maintenance_tasks",{"maintenance_task":row.check_item,"maintenance_type":"Preventive Maintenance","periodicity":"Yearly","start_date":nowdate(),"assign_to":frappe.session.user})
 if not maintenance.asset_maintenance_tasks:frappe.throw(_("No periodic maintenance items were selected."))
 maintenance.insert();frappe.db.set_value("Vehicle",doc.vehicle,"qorg_operational_status","Maintenance");return maintenance.name

@frappe.whitelist(methods=["POST"])
def confirm_passengers(name, passenger_rows):
    from . import feedback
    trip = _submitted(name)
    if not feedback.can_request():
        frappe.throw(_("Fleet management role required."), frappe.PermissionError)
    if trip.trip_status not in ("Returned", "Closed") or not trip.actual_return:
        frappe.throw(_("Record the return before confirming actual passengers."))
    selected = frappe.parse_json(passenger_rows) if isinstance(passenger_rows, str) else passenger_rows
    if not isinstance(selected, list) or any(not isinstance(value, str) for value in selected):
        frappe.throw(_("Select passenger rows from this trip."))
    selected = set(selected)
    rows = {row.name: row for row in trip.passengers or []}
    if not selected.issubset(rows):
        frappe.throw(_("Passenger rows must belong to this Vehicle Trip."))
    if trip.passengers_confirmed and selected == {row.name for row in rows.values() if row.attended_trip}:
        return trip.name
    if frappe.db.get_value("Trip Feedback", {"vehicle_trip": name, "docstatus": ["<", 2]}, "name", for_update=True):
        frappe.throw(_("Cancel or remove existing feedback before changing the confirmed passenger list."))
    for row in rows.values():
        frappe.db.set_value("Vehicle Passenger", row.name, "attended_trip", int(row.name in selected), update_modified=False)
    frappe.db.set_value("Vehicle Trip", name, "passengers_confirmed", 1)
    trip.add_comment("Info", _("Actual passenger list confirmed: {0} of {1} listed passengers.").format(len(selected), len(rows)))
    return trip.name


@frappe.whitelist(methods=["POST"])
def request_feedback(name):
    from . import feedback
    trip = _submitted(name)
    if not feedback.can_request():
        frappe.throw(_("Fleet management role required."), frappe.PermissionError)
    if trip.trip_status != "Closed" or not trip.passengers_confirmed:
        frappe.throw(_("Close the trip and confirm actual passengers before requesting feedback."))
    if not frappe.db.get_single_value("Fleet Settings", "request_feedback"):
        frappe.throw(_("Feedback requests are disabled."))
    feedback.matching_template(trip)  # fail before creating any requests if configuration is invalid
    result = {"created": 0, "existing": 0, "without_user": 0, "ambiguous_user": 0, "external_passengers": 0}
    result["external_passengers"] = sum(1 for row in trip.passengers or []
        if row.attended_trip and row.passenger_type == "External Person")
    employees = sorted(feedback.eligible_employees(trip))
    accounts = {employee: feedback.account_for(employee) for employee in employees}
    for employee in employees:
        existing = frappe.db.get_value("Trip Feedback", {"vehicle_trip": trip.name, "reviewer": employee,
                  "docstatus": ["<", 2]}, "name", for_update=True)
        if existing:
            result["existing"] += 1
            continue
        user = accounts[employee]
        if not user:
            result["without_user"] += 1
            continue
        if list(accounts.values()).count(user) != 1:
            result["ambiguous_user"] += 1
            continue
        if frappe.db.get_value("Trip Feedback", {"vehicle_trip": trip.name, "reviewer_user": user, "docstatus": ["<", 2]}, "name", for_update=True):
            result["existing"] += 1
            continue
        doc = frappe.get_doc({"doctype": "Trip Feedback", "vehicle_trip": trip.name,
                             "reviewer": employee})
        # Special server-only blank request. A manager cannot write ratings
        # on behalf of the passenger, even if the client sends different fields.
        with feedback.feedback_request(trip.name, employee):
            doc.insert(ignore_permissions=True)
        result["created"] += 1
    return result

@frappe.whitelist(methods=["POST"])
def make_incident_actions(name):
 trip=_submitted(name);created=[]
 for row in trip.incidents or []:
  if not row.action_required or row.task:continue
  task=frappe.get_doc({"doctype":"Task","subject":_("Trip Incident: {0}").format(row.incident_type),"project":trip.project,"description":row.description});task.insert();frappe.db.set_value(row.doctype,row.name,"task",task.name);created.append(task.name)
 return created


@frappe.whitelist(methods=["POST"])
def reopen_trip(name,reason):
 d=_submitted(name)
 if frappe.session.user!="Administrator" and "Fleet Manager" not in frappe.get_roles():frappe.throw(_("Fleet Manager role required."),frappe.PermissionError)
 if not reason or not str(reason).strip() or d.trip_status!="Closed":frappe.throw(_("A closed trip and correction reason are required."))
 if frappe.db.get_value("Trip Feedback",{"vehicle_trip":d.name,"docstatus":["<",2]},"name",for_update=True):frappe.throw(_("Cancel or remove active feedback before reopening the trip."))
 if d.travel_request:
  from .travel_state import is_closed
  travel=frappe.db.get_value("Travel Request",d.travel_request,["workflow_state","qorg_closed_on","qorg_reopened_on"],as_dict=True,for_update=True)
  if travel and is_closed(travel):frappe.throw(_("Reopen the associated travel request first."))
 lock_resources(d.vehicle,d.driver)
 if frappe.db.exists("Vehicle Trip",{"vehicle":d.vehicle,"name":["!=",d.name],"docstatus":1,"actual_departure":[">",d.actual_departure]}):frappe.throw(_("Later vehicle trips exist; review odometer history before reopening."))
 req=_locked("Vehicle Request",d.vehicle_request)
 if has_active_workflow(req.doctype) and req.workflow_state=="Completed":frappe.db.set_value(req.doctype,req.name,"workflow_state","Trip Created")
 d.add_comment("Info",_("Trip reopened for correction: {0}").format(str(reason)))
 values={"trip_status":"Returned"}
 if has_active_workflow(d.doctype):values["workflow_state"]="Post-trip Check"
 frappe.db.set_value(d.doctype,d.name,values)
 refresh_vehicle_status(d.vehicle)
 return d.name

@frappe.whitelist(methods=["POST"])
def close_trip(name):
    d = _submitted(name)
    if has_active_workflow(d.doctype):
        frappe.throw(_("Use the active workflow to close this trip."))
    if frappe.session.user != "Administrator" and "Fleet Manager" not in frappe.get_roles():
        frappe.throw(_("Fleet Manager role required."), frappe.PermissionError)
    if d.trip_status == "Closed":
        return d.name
    lock_resources(d.vehicle, d.driver)
    check_closed(d)
    frappe.db.set_value(d.doctype, d.name, "trip_status", "Closed")
    d.add_comment("Info", _("Trip closed after verifying return, inspection and vehicle log."))
    refresh_vehicle_status(d.vehicle)
    return d.name


@frappe.whitelist(methods=["POST"])
def resolve_feedback(name, resolution):
    from . import feedback
    if not feedback.can_manage():
        frappe.throw(_("Only a feedback manager may resolve follow-up."), frappe.PermissionError)
    doc = _locked("Trip Feedback", name)
    if doc.docstatus != 1 or not doc.follow_up_required or doc.follow_up_status != "Open":
        frappe.throw(_("Select a submitted evaluation with open follow-up."))
    if not (resolution or "").strip():
        frappe.throw(_("Document the follow-up resolution."))
    frappe.db.set_value(doc.doctype, doc.name, {"follow_up_status": "Resolved",
        "follow_up_resolution": resolution.strip(), "follow_up_resolved_by": frappe.session.user,
        "follow_up_resolved_on": now_datetime()})
    return doc.name
