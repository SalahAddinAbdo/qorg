from __future__ import annotations

from typing import Any

import frappe

EMPTY_VALUES = (None, "")


def get_company_settings(company: str | None):
    """Return the unique Company Feature Settings document, if configured."""
    if not company or not frappe.db.exists("DocType", "Company Feature Settings"):
        return None
    name = frappe.db.get_value(
        "Company Feature Settings", {"company": company, "enabled": 1}, "name"
    )
    return frappe.get_cached_doc("Company Feature Settings", name) if name else None


def get_effective_setting(
    fieldname: str,
    *,
    company: str | None = None,
    document_value: Any = None,
    global_doctype: str | None = None,
    global_fieldname: str | None = None,
    default: Any = None,
):
    """Resolve Document override -> Company default -> Global Single -> safe default.

    This is the canonical precedence helper for consolidating application settings. It
    does not create records or migrate data, so it is safe during the transition.
    """
    if document_value not in EMPTY_VALUES:
        return document_value
    settings = get_company_settings(company)
    if settings and settings.meta.has_field(fieldname):
        value = settings.get(fieldname)
        if value not in EMPTY_VALUES:
            return value
    if global_doctype and frappe.db.exists("DocType", global_doctype):
        global_doc = frappe.get_cached_doc(global_doctype)
        value = global_doc.get(global_fieldname or fieldname)
        if value not in EMPTY_VALUES:
            return value
    return default


def is_company_feature_enabled(fieldname: str, company: str | None, *, default: bool = False) -> bool:
    value = get_effective_setting(fieldname, company=company, default=default)
    return bool(frappe.utils.cint(value))


def get_company_effective_setting(
    fieldname: str,
    company: str | None,
    *,
    legacy_company_field: str | None = None,
    global_doctype: str | None = None,
    global_fieldname: str | None = None,
    default: Any = None,
):
    """Resolve canonical company setting with a non-destructive legacy fallback."""
    settings = get_company_settings(company)
    if settings and settings.meta.has_field(fieldname):
        value = settings.get(fieldname)
        if value not in EMPTY_VALUES and value != "Use Global":
            return value
    if company and legacy_company_field and frappe.get_meta("Company").has_field(legacy_company_field):
        value = frappe.db.get_value("Company", company, legacy_company_field)
        if value not in EMPTY_VALUES and value != "Inherit Accounts Settings":
            return value
    if global_doctype and frappe.db.exists("DocType", global_doctype):
        value = frappe.get_cached_doc(global_doctype).get(global_fieldname or fieldname)
        if value not in EMPTY_VALUES:
            return value
    return default


def is_company_setting_enabled(
    fieldname: str,
    company: str | None,
    *,
    legacy_company_field: str | None = None,
    global_doctype: str | None = None,
    global_fieldname: str | None = None,
    default: bool = True,
) -> bool:
    value = get_company_effective_setting(
        fieldname, company, legacy_company_field=legacy_company_field,
        global_doctype=global_doctype, global_fieldname=global_fieldname,
        default=default,
    )
    if isinstance(value, str):
        normalized = value.strip().lower()
        if normalized == "enabled":
            return True
        if normalized == "disabled":
            return False
    return bool(frappe.utils.cint(value))
