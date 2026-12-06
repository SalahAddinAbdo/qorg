from __future__ import annotations

import json
from pathlib import Path

import frappe
from frappe.modules.import_file import import_file_by_path

APP_PACKAGE = Path(__file__).resolve().parents[3]
MODULES = {
    "Management", "Finance and Funding", "Procurement and Contracts",
    "Inventory and Assets", "Projects and Results", "People and Workforce",
    "Travel and Fleet Operations", "Documents and Governance", "Administration and Setup",
}


def execute():
    """Force-sync the curated, compact QOrg sidebars after the v4.2 migration."""
    for path in sorted(APP_PACKAGE.glob("*/sidebar/*/*.json")):
        values = json.loads(path.read_text(encoding="utf-8"))
        if values.get("module") in MODULES:
            import_file_by_path(str(path), force=True, reset_permissions=True)
    frappe.clear_cache()
