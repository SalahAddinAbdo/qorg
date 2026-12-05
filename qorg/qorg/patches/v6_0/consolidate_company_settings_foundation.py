from __future__ import annotations

import frappe


def execute():
    """Foundation-only patch: refresh metadata and cache without altering values."""
    frappe.clear_cache(doctype="Company Feature Settings")
