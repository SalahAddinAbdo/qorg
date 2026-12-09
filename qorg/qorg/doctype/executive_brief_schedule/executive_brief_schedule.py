from __future__ import annotations
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError
import frappe
from frappe import _
from frappe.model.document import Document
class ExecutiveBriefSchedule(Document):
    def validate(self):
        if self.day_of_month and not 1 <= int(self.day_of_month) <= 28: frappe.throw(_("Day of Month must be between 1 and 28."))
        if int(self.max_attempts or 0) not in range(1,6): frappe.throw(_("Maximum Attempts must be between 1 and 5."))
        if int(self.retry_minutes or 0) not in range(5,1441): frappe.throw(_("Retry Delay must be between 5 and 1440 minutes."))
        try: ZoneInfo(self.timezone or "UTC")
        except ZoneInfoNotFoundError: frappe.throw(_("Enter a valid IANA timezone."))
        if not any(r.enabled and not r.opt_out for r in self.recipients): frappe.throw(_("At least one enabled recipient is required."))
    def on_update(self):
        if self.enabled and not self.next_run:
            from qorg.qorg.experience.executive_brief_delivery import calculate_next_run
            frappe.db.set_value(self.doctype,self.name,"next_run",calculate_next_run(self))
