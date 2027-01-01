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
        from qorg.qorg.experience.journey_configuration import SUPPORTED_PROVIDER_METHODS
        if self.enabled and method not in SUPPORTED_PROVIDER_METHODS:
            frappe.throw(_("Select a registered journey evidence provider method. Arbitrary Python calls are not supported."))
