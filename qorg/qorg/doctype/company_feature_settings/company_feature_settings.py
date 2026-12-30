from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

from qorg.qorg.enterprise_foundation.constants import CONFIGURATION_VERSION
from qorg.qorg.enterprise_foundation.features import normalize_company_feature_rows, validate_feature_rows
from qorg.qorg.enterprise_foundation.company_settings_links import invalid_company_links, LEGACY_VALIDATED_FIELDS


class CompanyFeatureSettings(Document):
    def validate(self):
        if not frappe.db.exists("Company", self.company):
            frappe.throw("Select a valid Company.")

        duplicate = frappe.db.get_value(
            "Company Feature Settings",
            {"company": self.company, "name": ("!=", self.name or "")},
            "name",
        )
        if duplicate:
            frappe.throw(f"Feature settings already exist for Company {self.company}.")

        self.minimum_gps_accuracy = max(flt(self.minimum_gps_accuracy), 0)
        if self.mobile_attendance_mode in ("Geofenced Attendance", "Field Attendance"):
            self.require_geolocation = 1
        if self.mobile_attendance_mode == "Disabled":
            self.require_geolocation = 0

        self._validate_company_scoped_defaults()
        self.configuration_version = CONFIGURATION_VERSION
        validate_feature_rows(self.get("features"))
        normalize_company_feature_rows(self)

    def _validate_company_scoped_defaults(self):
        issues = invalid_company_links(self)
        if frappe.flags.in_migrate or frappe.flags.in_patch:
            # Upgrade may encounter previously accepted posting defaults. Do
            # not destroy or block migration on them; the audit reports them.
            issues = [issue for issue in issues if issue["fieldname"] in LEGACY_VALIDATED_FIELDS]
        if issues:
            issue = issues[0]
            frappe.throw(_("{0}: {1} ({2}).").format(_(issue["label"]), issue["value"], _(issue["reason"])))

    def on_update(self):
        frappe.clear_cache()
