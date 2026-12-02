import re
import frappe
from frappe import _
from frappe.model.document import Document

class TimePermissionType(Document):
    def validate(self):
        self.type_code = (self.type_code or "").strip().upper()
        if not re.fullmatch(r"[A-Z0-9][A-Z0-9_-]{1,19}", self.type_code):
            frappe.throw(_("Type Code must contain 2 to 20 uppercase letters, numbers, underscores, or hyphens."))
        if self.type_kind == "Official Duty":
            self.paid_time = 1
