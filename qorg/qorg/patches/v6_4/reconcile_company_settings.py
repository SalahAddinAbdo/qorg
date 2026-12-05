from __future__ import annotations

import frappe
from frappe.utils import cint

from qorg.qorg.patches.v6_1.migrate_finance_payroll_shared_settings import (
    FIELD_MAP,
    normalize_legacy_value,
)


def _is_replaceable_default(current, df) -> bool:
    if current in (None, "", "Use Global"):
        return True

    default = df.default if df else None
    if not df or default in (None, ""):
        return False

    if df.fieldtype == "Check":
        return cint(current) == cint(default)

    return str(current) == str(default)


def execute():
    if not frappe.db.exists("DocType", "Company Feature Settings"):
        return

    company_meta = frappe.get_meta("Company")
    legacy_fields = [field for field in FIELD_MAP if company_meta.has_field(field)]
    if not legacy_fields:
        return

    for company in frappe.get_all("Company", pluck="name"):
        legacy = frappe.db.get_value(
            "Company", company, legacy_fields, as_dict=True
        ) or {}
        settings_name = frappe.db.get_value(
            "Company Feature Settings", {"company": company}, "name"
        )
        if not settings_name:
            continue

        doc = frappe.get_doc("Company Feature Settings", settings_name)
        changed = False

        for old_field, new_field in FIELD_MAP.items():
            if old_field not in legacy or not doc.meta.has_field(new_field):
                continue

            value = legacy.get(old_field)
            if value in (None, ""):
                continue

            df = doc.meta.get_field(new_field)
            value = normalize_legacy_value(
                old_field, new_field, value, df=df
            )
            current = doc.get(new_field)

            if current == value:
                continue
            if not _is_replaceable_default(current, df):
                continue

            doc.set(new_field, value)
            changed = True

        if changed:
            doc.flags.ignore_permissions = True
            doc.save()
