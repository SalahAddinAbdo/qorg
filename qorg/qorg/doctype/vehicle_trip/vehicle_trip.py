import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt
from qorg.qorg.employee_mobility.fleet_engine import calculate_trip
from qorg.qorg.employee_mobility.fleet_lifecycle import validate_trip_source, trip_transition, check_ready, refresh_request_vehicle, validate_passengers
class VehicleTrip(Document):
 def before_insert(self):
  if self.amended_from:
   self.trip_status="Prepared"
   for field in ("actual_departure","actual_return","closing_odometer","closing_fuel","vehicle_log","released_by","accepted_on","pretrip_inspection","posttrip_inspection"):
    self.set(field,None)
   self.opening_odometer=frappe.db.get_value("Vehicle",self.vehicle,"last_odometer") or 0
 def validate(self):
  request=validate_trip_source(self)
  validate_passengers(self,request.capacity_required)
  if self.docstatus == 0:
   self.passengers_confirmed = 0
   for row in self.passengers or []: row.attended_trip = 0
  if self.planned_return<=self.planned_departure:frappe.throw(_("Planned Return must be after Planned Departure."))
  if self.closing_odometer and self.closing_odometer<self.opening_odometer:frappe.throw(_("Closing Odometer cannot be less than Opening Odometer."))
  calculate_trip(self)
  for row in self.incidents or []:
   if row.severity in ("High","Critical") and not row.action_required:row.action_required=1
  if self.docstatus==0 and (self.actual_departure or self.actual_return or self.trip_status!="Prepared"):frappe.throw(_("Draft trips cannot contain operational state changes."))
 def before_submit(self):
  if self.actual_departure or self.actual_return or self.trip_status!="Prepared":frappe.throw(_("Submit a prepared trip before recording operational state changes."))
  self.passengers_confirmed=0
  for row in self.passengers or []:row.attended_trip=0
  check_ready(self)
  if flt(self.opening_odometer)!=flt(frappe.db.get_value("Vehicle",self.vehicle,"last_odometer")):frappe.throw(_("Opening Odometer must match the Vehicle last odometer."))
  self.trip_status="Ready"
 def on_submit(self):
  refresh_request_vehicle(self)
 def before_update_after_submit(self):
  previous=self.get_doc_before_save()
  # Operational readings/links/state are written only by the controlled API.
  controlled=("actual_departure","actual_return","trip_status","closing_odometer","closing_fuel","vehicle_log","released_by","accepted_on","pretrip_inspection","posttrip_inspection","passengers_confirmed")
  if previous and any(self.get(f)!=previous.get(f) for f in controlled):frappe.throw(_("Use the trip actions to update operational data."))
  if previous and [(r.name, r.employee, r.external_person, r.passenger_type, r.attended_trip) for r in self.passengers or []] != [(r.name, r.employee, r.external_person, r.passenger_type, r.attended_trip) for r in previous.passengers or []]:frappe.throw(_("Use Confirm Actual Passengers to change attendance; the submitted passenger list is fixed."))
  if previous and previous.trip_status in ("Returned","Closed"):
   for table in ("fuel_entries","incidents"):
    if [[r.get(f.fieldname) for f in r.meta.fields] for r in self.get(table) or []]!=[[r.get(f.fieldname) for f in r.meta.fields] for r in previous.get(table) or []]:frappe.throw(_("Returned trip fuel and incidents are frozen; use controlled correction."))
  calculate_trip(self)
  for row in self.incidents or []:
   if row.severity in ("High","Critical"):row.action_required=1
  trip_transition(self)
 def on_update_after_submit(self):
  refresh_request_vehicle(self)
 def before_cancel(self):
  frappe.db.get_value("Vehicle Trip",self.name,"name",for_update=True)
  if self.trip_status=="In Progress":frappe.throw(_("Return an active trip before cancellation."))
  if self.vehicle_log and frappe.db.get_value("Vehicle Log",self.vehicle_log,"docstatus")!=2:frappe.throw(_("Cancel or remove the linked Vehicle Log first."))
  if frappe.db.exists("Trip Feedback",{"vehicle_trip":self.name,"docstatus":["<",2]}):frappe.throw(_("Cancel or remove linked feedback first."))
 def before_discard(self):
  self.before_cancel()
 def on_cancel(self):
  self.db_set("trip_status","Cancelled")
  refresh_request_vehicle(self)
 def on_discard(self):
  self.db_set("trip_status","Cancelled")
  refresh_request_vehicle(self)
