import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate
class DriverProfile(Document):
 def validate(self):
  if self.license_expiry and getdate(self.license_expiry)<getdate():self.active=0
  for row in self.vehicle_classes or []:
   if row.effective_to and row.effective_from and row.effective_to<row.effective_from:frappe.throw(_("Vehicle Class end date cannot be before start date in row {0}.").format(row.idx))
