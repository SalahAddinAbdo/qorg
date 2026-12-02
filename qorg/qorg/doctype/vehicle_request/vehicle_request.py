import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.employee_mobility.fleet_engine import validate_allocation
from qorg.qorg.employee_mobility.routing import set_initial_responsibility
class VehicleRequest(Document):
 def validate(self):
  if self.is_new():set_initial_responsibility(self)
  self.requester_user=frappe.db.get_value("Employee",self.requester,"user_id")
  if self.required_until<=self.required_from:frappe.throw(_("Required Until must be after Required From."))
  if self.capacity_required<1:frappe.throw(_("Capacity Required must be at least one."))
  if len(self.passengers or [])>self.capacity_required:frappe.throw(_("Passenger count exceeds requested capacity."))
  previous=None
  for row in sorted(self.route or [],key=lambda r:r.sequence):
   if row.planned_arrival<=row.planned_departure:frappe.throw(_("Route arrival must be after departure in row {0}.").format(row.idx))
   if previous and row.planned_departure<previous:frappe.throw(_("Route rows overlap at row {0}.").format(row.idx))
   previous=row.planned_arrival
  if self.vehicle or self.driver:validate_allocation(self)
  self.conflict_status="Available" if self.vehicle and self.driver else "Not Checked"
