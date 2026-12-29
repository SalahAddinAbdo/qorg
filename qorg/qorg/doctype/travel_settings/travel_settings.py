import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint

class TravelSettings(Document):
    def validate(self):
        if cint(self.report_due_days) < 0:
            frappe.throw(_("Report Due Days cannot be negative."))
