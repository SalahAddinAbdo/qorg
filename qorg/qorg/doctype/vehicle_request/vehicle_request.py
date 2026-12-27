import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.employee_mobility.fleet_engine import validate_allocation
from qorg.qorg.employee_mobility.fleet_lifecycle import request_transition, ensure_request, refresh_request_vehicle, has_active_workflow
from frappe.utils import get_datetime
from qorg.qorg.employee_mobility.routing import set_initial_responsibility
class VehicleRequest(Document):
 def validate(self):
  if not frappe.db.exists("Employee",{"name":self.requester,"company":self.company,"status":"Active"}):frappe.throw(_("Requester must be an active employee of the company."))
  if self.is_new() and has_active_workflow(self.doctype):set_initial_responsibility(self)
  self.requester_user=frappe.db.get_value("Employee",self.requester,"user_id")
  if get_datetime(self.required_until)<=get_datetime(self.required_from):frappe.throw(_("Required Until must be after Required From."))
  if self.capacity_required<1:frappe.throw(_("Capacity Required must be at least one."))
  if len(self.passengers or [])>self.capacity_required:frappe.throw(_("Passenger count exceeds requested capacity."))
  previous=None
  for row in sorted(self.route or [],key=lambda r:r.sequence):
   if get_datetime(row.planned_departure)<get_datetime(self.required_from) or get_datetime(row.planned_arrival)>get_datetime(self.required_until):frappe.throw(_("Route must stay inside the approved request window."))
   if get_datetime(row.planned_arrival)<=get_datetime(row.planned_departure):frappe.throw(_("Route arrival must be after departure in row {0}.").format(row.idx))
   if previous and get_datetime(row.planned_departure)<previous:frappe.throw(_("Route rows overlap at row {0}.").format(row.idx))
   previous=get_datetime(row.planned_arrival)
  if self.vehicle or self.driver:validate_allocation(self)
  self.conflict_status="Available" if self.vehicle and self.driver else "Not Checked"

 def before_submit(self):
  ensure_request(self)
 def before_update_after_submit(self):
  request_transition(self)
 def on_submit(self):
  refresh_request_vehicle(self)
 def on_update_after_submit(self):
  refresh_request_vehicle(self)
 def before_cancel(self):
  if frappe.db.exists("Vehicle Trip",{"vehicle_request":self.name,"docstatus":["<",2]}):frappe.throw(_("Cancel or remove linked trips first."))
 def on_cancel(self):
  refresh_request_vehicle(self)
