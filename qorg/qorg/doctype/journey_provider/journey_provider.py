from __future__ import annotations
import re
import frappe
from frappe import _
from frappe.model.document import Document
KEY=re.compile(r"^[a-z][a-z0-9_]{1,63}$")
class JourneyProvider(Document):
    def validate(self):
        if not KEY.fullmatch(self.provider_key or ""):
            frappe.throw(_("Provider Key must use lowercase letters, numbers and underscores."))
        method=(self.method or "").strip()
        if not method.startswith("qorg.") or "._" in method or method.endswith("._"):
            frappe.throw(_("Provider Method must be a public method inside the application namespace."))
