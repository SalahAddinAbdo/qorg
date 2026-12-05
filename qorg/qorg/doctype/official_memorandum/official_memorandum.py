from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime


LEGACY_LANGUAGE_CODES = {
    "Arabic": "ar",
    "English": "en",
    "Bilingual": "en",
}


class OfficialMemorandum(Document):
    def before_validate(self):
        if self.language in LEGACY_LANGUAGE_CODES:
            self.language = LEGACY_LANGUAGE_CODES[self.language]

    def validate(self):
        if not self.recipients:
            frappe.throw(_("At least one recipient is required."))
        if not any(row.recipient_role in ("Primary", "To") for row in self.recipients):
            frappe.throw(_("At least one recipient must have the role Primary or To."))
        if self.include_data_table and not self.data_rows:
            frappe.throw(_("Add at least one Data Row when structured data is enabled."))
        if not self.include_data_table:
            self.set("data_rows", [])

    def before_submit(self):
        self.issued_on = now_datetime()
