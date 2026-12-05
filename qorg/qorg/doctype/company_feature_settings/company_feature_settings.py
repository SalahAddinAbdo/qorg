from __future__ import annotations

import frappe
from frappe.model.document import Document
from frappe.utils import flt

from qorg.qorg.enterprise_foundation.constants import CONFIGURATION_VERSION
from qorg.qorg.enterprise_foundation.features import normalize_company_feature_rows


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
        normalize_company_feature_rows(self)

    def _validate_company_scoped_defaults(self):
        for fieldname in (
            "default_budget_period",
            "default_budget_period_rule",
            "default_payroll_cost_policy",
            "default_cost_distribution_profile",
            "default_shared_cost_rule",
            "default_procurement_policy",
        ):
            value = self.get(fieldname)
            if not value:
                continue
            df = self.meta.get_field(fieldname)
            if not df or not df.options or not frappe.db.exists("DocType", df.options):
                continue
            target_meta = frappe.get_meta(df.options)
            if not target_meta.has_field("company"):
                continue
            linked_company = frappe.db.get_value(df.options, value, "company")
            if linked_company and linked_company != self.company:
                frappe.throw(f"{df.label} must belong to Company {self.company}.")

    def on_update(self):
        frappe.clear_cache()
