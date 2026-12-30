import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.inventory_asset_custody.incident_repair import validate_incident, guard_cancel_incident
class AssetIncident(Document):
 def before_insert(self):
  if self.amended_from: self.incident_status = "Draft"
 def validate(self):
  if bool(self.item_code)==bool(self.asset): frappe.throw(_("Select either Item Code or Asset."))
  if self.decision=="Repair" and not self.asset: frappe.throw(_("Repair requires an Asset."))
  validate_incident(self)
 def before_submit(self):
  if not self.decision or self.decision=="Pending": frappe.throw(_("A decision is required."))
  if self.decision!="No Action" and not self.corrective_action: frappe.throw(_("Corrective Action is required."))
 def on_submit(self): self.db_set("incident_status","Resolved")
 def before_cancel(self): guard_cancel_incident(self)
 def before_discard(self): guard_cancel_incident(self)
 def on_cancel(self): self.db_set("incident_status","Cancelled")
 def on_discard(self): self.db_set("incident_status","Cancelled")
