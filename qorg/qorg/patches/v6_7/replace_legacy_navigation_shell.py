from __future__ import annotations

import frappe


def execute():
    """Remove the former single-app navigation shell after domain sidebars are synced."""
    for doctype, name in (("Desktop Icon", "Q Org"), ("Workspace Sidebar", "Q Org")):
        if frappe.db.exists(doctype, name):
            frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
