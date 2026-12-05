from __future__ import annotations

import frappe


def execute():
    """Ensure every Company has one canonical settings record without overwriting values."""
    if not frappe.db.exists("DocType", "Company Feature Settings"):
        return

    for company in frappe.get_all("Company", pluck="name"):
        if frappe.db.exists("Company Feature Settings", {"company": company}):
            continue
        doc = frappe.new_doc("Company Feature Settings")
        doc.company = company
        doc.enabled = 1
        doc.flags.ignore_permissions = True
        doc.insert()
