from __future__ import annotations

import json
from pathlib import Path

import frappe
from frappe.modules.import_file import import_file_by_path

APP_PACKAGE = Path(__file__).resolve().parents[3]
MODULES = (
    "Management", "Finance and Funding", "Procurement and Contracts",
    "Inventory and Assets", "Projects and Results", "People and Workforce",
    "Travel and Fleet Operations", "Documents and Governance", "Administration and Setup",
)


def execute():
    """Install current Sidebar records, then remove QOrg's archived navigation."""
    if not frappe.db.exists("DocType", "Sidebar"):
        frappe.throw("Frappe Sidebar DocType is required before installing QOrg navigation.")

    imported = set()
    for path in sorted(APP_PACKAGE.glob("*/sidebar/*/*.json")):
        values = json.loads(path.read_text(encoding="utf-8"))
        if values.get("doctype") == "Sidebar" and values.get("module") in MODULES:
            import_file_by_path(str(path), force=True, reset_permissions=True)
            imported.add(values["name"])

    missing = set(MODULES) - imported
    if missing:
        frappe.throw(f"Missing QOrg Sidebar fixtures: {', '.join(sorted(missing))}")

    # Remove only QOrg's archived records. The DocType stays framework-owned.
    if frappe.db.exists("DocType", "Workspace Sidebar"):
        for module in MODULES:
            if frappe.db.exists("Workspace Sidebar", module):
                frappe.delete_doc("Workspace Sidebar", module, ignore_permissions=True, force=True)
        if frappe.db.exists("Workspace Sidebar", "Q Org"):
            frappe.delete_doc("Workspace Sidebar", "Q Org", ignore_permissions=True, force=True)

    frappe.clear_cache()
