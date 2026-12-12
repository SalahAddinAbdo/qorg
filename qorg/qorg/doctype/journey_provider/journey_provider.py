from __future__ import annotations

import re

import frappe
from frappe import _
from frappe.model.document import Document

KEY = re.compile(r"^[a-z][a-z0-9_]{1,63}$")


def _slug(value):
    return re.sub(r"[^a-z0-9]+", "_", (value or "").lower()).strip("_")


class JourneyProvider(Document):
    def before_validate(self):
        if not self.provider_key:
            self.provider_key = _slug(self.label)

    def validate(self):
        if not KEY.fullmatch(self.provider_key or ""):
            frappe.throw(_("Provider Key must use lowercase letters, numbers and underscores."))
        method = (self.method or "").strip()
        if not method.startswith("qorg.") or "._" in method or method.endswith("._"):
            frappe.throw(_("Provider Method must be a public method inside the application namespace."))
        try:
            frappe.get_attr(method)
        except Exception:
            frappe.throw(_("Provider Method could not be imported. Check the full public Python path."))
