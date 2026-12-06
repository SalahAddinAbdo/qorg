from __future__ import annotations

import json
from pathlib import Path

import frappe

APP_PACKAGE = Path(__file__).resolve().parents[2]
LEGACY_NAME = "Q Org"
DOMAIN_MODULES = (
    "Management",
    "Finance and Funding",
    "Procurement and Contracts",
    "Inventory and Assets",
    "Projects and Results",
    "People and Workforce",
    "Travel and Fleet Operations",
    "Documents and Governance",
    "Administration and Setup",
)


def _load_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def _upsert_standard_doc(doctype: str, values: dict) -> None:
    name = values["name"]
    if frappe.db.exists(doctype, name):
        doc = frappe.get_doc(doctype, name)
        doc.update(values)
    else:
        doc = frappe.get_doc({"doctype": doctype, **values})
    doc.flags.ignore_permissions = True
    doc.flags.ignore_links = True
    doc.save(ignore_permissions=True)


def _remove_legacy_shell() -> None:
    for doctype in ("Desktop Icon", "Workspace Sidebar"):
        if frappe.db.exists(doctype, LEGACY_NAME):
            frappe.delete_doc(doctype, LEGACY_NAME, ignore_permissions=True, force=True)


def _clear_desktop_layouts() -> None:
    # v16 stores per-user desktop state separately. With no user customizations to
    # preserve, rebuilding it prevents stale/ghost Q Org icons overriding standards.
    if not frappe.db.exists("DocType", "Desktop Layout"):
        return
    for name in frappe.get_all("Desktop Layout", pluck="name"):
        frappe.delete_doc("Desktop Layout", name, ignore_permissions=True, force=True)


def _hide_technical_module() -> None:
    if not frappe.db.exists("Module Def", "QOrg"):
        return
    meta = frappe.get_meta("Module Def")
    if meta.has_field("hidden"):
        frappe.db.set_value("Module Def", "QOrg", "hidden", 1, update_modified=False)


def provision_frappe16_navigation() -> None:
    """Reconcile v16 domain icons after migrate orphan cleanup has completed."""
    _remove_legacy_shell()

    icon_dir = APP_PACKAGE / "desktop_icon"
    for path in sorted(icon_dir.glob("*.json")):
        values = _load_json(path)
        values.pop("doctype", None)
        _upsert_standard_doc("Desktop Icon", values)

    # Module-local sidebars are synced by Frappe. Assert their expected records
    # remain visible and remove only the obsolete generated application shell.
    for module in DOMAIN_MODULES:
        if frappe.db.exists("Workspace Sidebar", module):
            frappe.db.set_value("Workspace Sidebar", module, "module", module, update_modified=False)

    _clear_desktop_layouts()
    _hide_technical_module()
    frappe.clear_cache()
