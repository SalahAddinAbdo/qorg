import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


class FleetSettings(Document):
    def validate(self):
        if int(self.feedback_due_days or 0) < 0:
            frappe.throw(_("Feedback due days cannot be negative."))
        if not 0 <= flt(self.rating_threshold) <= 5:
            frappe.throw(_("Rating threshold must be between zero and five."))
