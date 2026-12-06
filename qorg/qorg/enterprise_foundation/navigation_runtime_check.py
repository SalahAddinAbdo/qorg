from __future__ import annotations

import json

import frappe

MODULES = (
    "Management", "Finance and Funding", "Procurement and Contracts",
    "Inventory and Assets", "Projects and Results", "People and Workforce",
    "Travel and Fleet Operations", "Documents and Governance", "Administration and Setup",
)


def run():
    result = {"modules": {}, "archived_workspace_sidebars": [], "ok": True}
    if frappe.db.exists("DocType", "Workspace Sidebar"):
        result["archived_workspace_sidebars"] = frappe.get_all(
            "Workspace Sidebar", filters={"name": ("in", MODULES)}, pluck="name"
        )
    result["ok"] = not result["archived_workspace_sidebars"]

    for module in MODULES:
        sidebar = frappe.get_doc("Sidebar", module) if frappe.db.exists("Sidebar", module) else None
        workspace_name = frappe.db.get_value(
            "Workspace", {"module": module, "public": 1, "is_hidden": 0}, "name"
        )
        workspace = frappe.get_doc("Workspace", workspace_name) if workspace_name else None
        items = sidebar.items if sidebar else []
        first = items[0] if items else None
        section_layout_ok = all(
            row.idx < len(items) and items[row.idx].child == 1
            for row in items if row.type == "Section Break"
        )
        targets_ok = True
        for row in items:
            if row.type != "Link" or not row.link_to:
                continue
            if row.link_type in ("DocType", "Report", "Workspace", "Dashboard", "Page"):
                targets_ok = targets_ok and bool(frappe.db.exists(row.link_type, row.link_to))
        data = {
            "sidebar_exists": bool(sidebar),
            "doctype": sidebar.doctype if sidebar else None,
            "app": sidebar.app if sidebar else None,
            "module": sidebar.module if sidebar else None,
            "items": len(items),
            "first_label": first.label if first else None,
            "first_link_type": first.link_type if first else None,
            "first_link_to": first.link_to if first else None,
            "section_layout_ok": section_layout_ok,
            "targets_ok": targets_ok,
            "workspace": workspace_name,
            "charts": len(workspace.charts) if workspace else 0,
            "number_cards": len(workspace.number_cards) if workspace else 0,
        }
        data["ok"] = bool(
            sidebar and sidebar.doctype == "Sidebar" and sidebar.app == "qorg"
            and sidebar.module == module and sidebar.standard == 1
            and 2 <= len(items) <= 24 and first and first.label == "Home"
            and first.link_type == "Workspace" and section_layout_ok and targets_ok
            and workspace and len(workspace.charts) == 2 and len(workspace.number_cards) == 3
        )
        result["modules"][module] = data
        result["ok"] = result["ok"] and data["ok"]

    print(frappe.as_json(result, indent=2))
    return result
