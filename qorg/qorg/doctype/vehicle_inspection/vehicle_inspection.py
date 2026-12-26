import frappe
from frappe import _
from frappe.model.document import Document
class VehicleInspection(Document):
 def validate(self):
  if self.vehicle_trip:
   trip=frappe.get_doc("Vehicle Trip",self.vehicle_trip)
   if trip.vehicle!=self.vehicle or trip.docstatus==2:frappe.throw(_("Inspection vehicle must match the active trip."))
   if self.inspection_type=="Pre-trip" and trip.actual_departure:frappe.throw(_("Pre-trip inspection must precede departure."))
   if self.inspection_type=="Post-trip" and not trip.actual_return:frappe.throw(_("Post-trip inspection requires return."))
  if not self.items:frappe.throw(_("Add at least one Inspection Item."))
  if any(not row.condition for row in self.items):
   self.result=None
   if self.docstatus==1:frappe.throw(_("Complete all inspection conditions before submission."))
   return
  conditions={row.condition for row in self.items}
  self.result="Unsafe" if "Unsafe" in conditions else ("Conditional" if "Needs Attention" in conditions else "Ready")
 def before_submit(self):
  if any(not row.condition for row in self.items):frappe.throw(_("Complete all inspection conditions before submission."))
 def on_submit(self):
  from qorg.qorg.employee_mobility.fleet_api import refresh_vehicle_status
  refresh_vehicle_status(self.vehicle)
 def before_cancel(self):
  if self.vehicle_trip:
   trip=frappe.get_doc("Vehicle Trip",self.vehicle_trip)
   if trip.docstatus==1 and (trip.pretrip_inspection==self.name or trip.posttrip_inspection==self.name):
    frappe.throw(_("Cannot cancel an inspection used by a submitted trip."))
 def on_cancel(self):
  from qorg.qorg.employee_mobility.fleet_api import refresh_vehicle_status
  refresh_vehicle_status(self.vehicle)
