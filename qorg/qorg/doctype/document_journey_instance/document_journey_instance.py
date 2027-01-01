from __future__ import annotations

import hashlib

from frappe.model.document import Document


class DocumentJourneyInstance(Document):
    """System-maintained advisory snapshot. Not an enforcement record."""

    def before_naming(self):
        self._set_instance_key()

    def before_validate(self):
        self.guidance_only = 1
        self._set_instance_key()

    def _set_instance_key(self):
        if self.journey and self.root_document_type and self.root_document:
            raw = f"{self.journey}|{self.root_document_type}|{self.root_document}"
            self.instance_key = f"DJI-{hashlib.sha256(raw.encode()).hexdigest()[:32]}"
