import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, cint


class FleetSettings(Document):
    def validate(self):
        if cint(self.allocation_buffer) < 0:
            frappe.throw(_("Allocation buffer cannot be negative."))
        if cint(self.return_grace_minutes) < 10:
            frappe.throw(_("Return grace must be at least 10 minutes for the native notification scheduler."))
        if int(self.feedback_due_days or 0) < 0:
            frappe.throw(_("Feedback due days cannot be negative."))
        if not 0 <= flt(self.rating_threshold) <= 5:
            frappe.throw(_("Rating threshold must be between zero and five."))

    def on_update(self):
        if self.has_value_changed("return_grace_minutes"):
            from qorg.qorg.employee_mobility.fleet_notify import sync_return_grace
            sync_return_grace(self.return_grace_minutes, warn=True)
