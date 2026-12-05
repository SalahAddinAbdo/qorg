from __future__ import annotations

import frappe

ROLLBACK_MAP = {
    "custom_posted_allocation_rollback_policy": "posted_allocation_rollback_policy",
    "custom_original_cancellation_within_days": "original_cancellation_within_days",
    "custom_require_allocation_cancellation_reason": "require_allocation_cancellation_reason",
}


def execute():
    if not frappe.db.exists("DocType", "Company Feature Settings"):
        return
    company_meta = frappe.get_meta("Company")
    available = [field for field in ROLLBACK_MAP if company_meta.has_field(field)]
    if not available:
        return
    for company in frappe.get_all("Company", pluck="name"):
        legacy = frappe.db.get_value("Company", company, available, as_dict=True) or {}
        if not any(value not in (None, "") for value in legacy.values()):
            continue
        name = frappe.db.get_value("Company Feature Settings", {"company": company}, "name")
        doc = frappe.get_doc("Company Feature Settings", name) if name else frappe.new_doc("Company Feature Settings")
        if not name:
            doc.company = company
            doc.enabled = 1
        changed = False
        for old_field, new_field in ROLLBACK_MAP.items():
            value = legacy.get(old_field)
            if value in (None, "") or not doc.meta.has_field(new_field):
                continue
            df = doc.meta.get_field(new_field)
            current = doc.get(new_field)
            if current not in (None, "", df.default if df else None):
                continue
            doc.set(new_field, value)
            changed = True
        if changed:
            doc.flags.ignore_permissions = True
            doc.save()
