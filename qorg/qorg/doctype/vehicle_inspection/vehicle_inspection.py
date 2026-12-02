import frappe
from frappe import _
from frappe.model.document import Document
class VehicleInspection(Document):
 def validate(self):
  if not self.items:frappe.throw(_("Add at least one Inspection Item."))
  conditions={row.condition for row in self.items}
  self.result="Unsafe" if "Unsafe" in conditions else ("Conditional" if "Needs Attention" in conditions else "Ready")
 def on_submit(self):
  if self.result=="Unsafe" and self.vehicle_trip:
   frappe.db.set_value("Vehicle Trip",self.vehicle_trip,"trip_status","Prepared")
