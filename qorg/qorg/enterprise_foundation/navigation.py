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


def _load_icon_definitions() -> list[dict]:
    definitions = []
    for path in sorted((APP_PACKAGE / "desktop_icon").glob("*.json")):
        values = json.loads(path.read_text(encoding="utf-8"))
        values.pop("doctype", None)
        definitions.append(values)
    return definitions


def _rebuild_standard_icons() -> None:
    """Recreate app-owned icons after Frappe's orphan cleanup.

    Frappe v16 may delete a standard Desktop Icon during migration while the
    document cache still contains its former name. Updating that stale document
    raises DoesNotExistError from check_if_latest. Deleting the app-owned rows
    directly, clearing the document cache, then inserting fresh documents avoids
    that race and also rebuilds parent Folder records before child Link records.
    """
    definitions = _load_icon_definitions()
    names = [values["name"] for values in definitions]

    if names:
        frappe.db.delete("Desktop Icon", {"name": ("in", names)})
    frappe.db.delete("Desktop Icon", {"name": LEGACY_NAME})
    frappe.clear_document_cache("Desktop Icon")

    ordered = sorted(
        definitions,
        key=lambda values: (
            0 if values.get("icon_type") == "Folder" else 1,
            int(values.get("idx") or 0),
            values["name"],
        ),
    )
    for values in ordered:
        doc = frappe.get_doc({"doctype": "Desktop Icon", **values})
        doc.flags.ignore_links = True
        doc.insert(ignore_permissions=True, ignore_if_duplicate=False)


def _remove_legacy_sidebar() -> None:
    if frappe.db.exists("Workspace Sidebar", LEGACY_NAME):
        frappe.delete_doc(
            "Workspace Sidebar", LEGACY_NAME, ignore_permissions=True, force=True
        )


def _clear_desktop_layouts() -> None:
    if not frappe.db.exists("DocType", "Desktop Layout"):
        return
    # No user desktop customizations exist on the target site. Removing the
    # stored layouts forces Desk to rebuild from the standard icon hierarchy.
    frappe.db.delete("Desktop Layout")
    frappe.clear_document_cache("Desktop Layout")


def _hide_technical_module() -> None:
    if not frappe.db.exists("Module Def", "QOrg"):
        return
    meta = frappe.get_meta("Module Def")
    if meta.has_field("hidden"):
        frappe.db.set_value("Module Def", "QOrg", "hidden", 1, update_modified=False)


def provision_frappe16_navigation() -> None:
    """Reconcile QOrg navigation after Frappe's migration cleanup stages."""
    _rebuild_standard_icons()
    _remove_legacy_sidebar()

    for module in DOMAIN_MODULES:
        if frappe.db.exists("Workspace Sidebar", module):
            frappe.db.set_value(
                "Workspace Sidebar", module, "module", module, update_modified=False
            )

    _clear_desktop_layouts()
    _hide_technical_module()
    frappe.clear_cache()
