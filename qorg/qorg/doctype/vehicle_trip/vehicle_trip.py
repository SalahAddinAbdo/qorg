import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.employee_mobility.fleet_engine import calculate_trip
class VehicleTrip(Document):
 def validate(self):
  if self.planned_return<=self.planned_departure:frappe.throw(_("Planned Return must be after Planned Departure."))
  if self.closing_odometer and self.closing_odometer<self.opening_odometer:frappe.throw(_("Closing Odometer cannot be less than Opening Odometer."))
  calculate_trip(self)
  for row in self.incidents or []:
   if row.severity in ("High","Critical") and not row.action_required:row.action_required=1
 def on_submit(self):
  if self.opening_odometer<frappe.db.get_value("Vehicle",self.vehicle,"last_odometer"):frappe.throw(_("Opening Odometer is below the Vehicle last odometer."))
 def on_cancel(self):
  if self.vehicle_log and frappe.db.get_value("Vehicle Log",self.vehicle_log,"docstatus")==1:frappe.throw(_("Cancel the linked Vehicle Log first."))
