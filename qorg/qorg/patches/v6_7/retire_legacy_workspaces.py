from __future__ import annotations

import frappe

LEGACY_WORKSPACES = (
    "Q Management Hub",
    "People & Recruitment",
    "Projects & Tasks",
    "Workflow & Documents",
    "Master Data",
    "Reports & Analytics",
    "Organizational Settings",
    "Governance Accountability",
)


def execute():
    """Permanently remove superseded pages when no user workspace must be retained."""
    for name in LEGACY_WORKSPACES:
        if frappe.db.exists("Workspace", name):
            frappe.delete_doc("Workspace", name, ignore_permissions=True, force=True)
