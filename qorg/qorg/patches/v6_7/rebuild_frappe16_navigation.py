from __future__ import annotations

import frappe

LEGACY_DESKTOP_ICONS = (
    "Q Org",
)

LEGACY_SIDEBARS = (
    "Q Org",
)


def execute():
    for name in LEGACY_DESKTOP_ICONS:
        if frappe.db.exists("Desktop Icon", name):
            frappe.delete_doc("Desktop Icon", name, ignore_permissions=True, force=True)
    for name in LEGACY_SIDEBARS:
        if frappe.db.exists("Workspace Sidebar", name):
            frappe.delete_doc("Workspace Sidebar", name, ignore_permissions=True, force=True)

    # QOrg remains an internal technical module because existing controllers,
    # DocTypes and reports still live in qorg.qorg. It must not be a navigation entry.
    if frappe.db.exists("Module Def", "QOrg") and frappe.get_meta("Module Def").has_field("hidden"):
        frappe.db.set_value("Module Def", "QOrg", "hidden", 1, update_modified=False)
