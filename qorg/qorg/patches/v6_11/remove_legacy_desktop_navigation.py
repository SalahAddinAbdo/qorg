from __future__ import annotations

import frappe

LEGACY_DESKTOP_ICONS = (
    "Q Org", "Executive", "Finance", "Procurement", "Operations", "Projects",
    "People", "Mobility", "Governance", "Administration", "Management Overview",
    "Finance and Funding", "Procurement and Contracts", "Inventory and Assets",
    "Projects and Results", "People and Workforce", "Travel and Fleet Operations",
    "Documents and Governance", "Administration and Setup",
)
LEGACY_WORKSPACE_SIDEBARS = (
    "Q Org", "Management", "Finance and Funding", "Procurement and Contracts",
    "Inventory and Assets", "Projects and Results", "People and Workforce",
    "Travel and Fleet Operations", "Documents and Governance", "Administration and Setup",
)


def execute():
    if frappe.db.exists("DocType", "Desktop Icon"):
        frappe.db.delete("Desktop Icon", {"name": ("in", LEGACY_DESKTOP_ICONS)})
        frappe.clear_document_cache("Desktop Icon")
    if frappe.db.exists("DocType", "Workspace Sidebar"):
        frappe.db.delete("Workspace Sidebar", {"name": ("in", LEGACY_WORKSPACE_SIDEBARS)})
        frappe.clear_document_cache("Workspace Sidebar")
    frappe.clear_cache()
