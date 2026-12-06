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


def _module_fixture_paths(pattern: str):
    for path in sorted(APP_PACKAGE.glob(pattern)):
        values = json.loads(path.read_text(encoding="utf-8"))
        if values.get("module") in MODULES:
            yield path


def execute():
    """Force-sync QOrg's standard analytics, Home workspaces and module sidebars."""
    # Import dependencies before the Workspaces that reference them, then the
    # Sidebar records that make each Workspace the module landing page.
    for pattern in (
        "*/dashboard_chart/*/*.json",
        "*/number_card/*/*.json",
        "*/workspace/*/*.json",
        "*/sidebar/*/*.json",
    ):
        for path in _module_fixture_paths(pattern):
            import_file_by_path(str(path), force=True, reset_permissions=True)
    frappe.clear_cache()
