from __future__ import annotations

import json

import frappe

MODULES = (
    "Management", "Finance and Funding", "Procurement and Contracts",
    "Inventory and Assets", "Projects and Results", "People and Workforce",
    "Travel and Fleet Operations", "Documents and Governance", "Administration and Setup",
)


def run():
    boot = frappe.sessions.get()
    boot_sidebars = boot.get("module_sidebars") or {}
    result = {
        "technical_qorg_sidebar_present": "QOrg" in boot_sidebars,
        "modules": {},
        "ok": "QOrg" not in boot_sidebars,
    }
    for module in MODULES:
        workspace_name = frappe.db.get_value(
            "Workspace", {"module": module, "public": 1, "is_hidden": 0}, "name"
        )
        workspace = frappe.get_doc("Workspace", workspace_name) if workspace_name else None
        sidebar = frappe.get_doc("Workspace Sidebar", module) if frappe.db.exists("Workspace Sidebar", module) else None
        boot_sidebar = boot_sidebars.get(module) or {}
        boot_items = boot_sidebar.get("items") or []
        chart_names = [row.chart_name for row in workspace.charts] if workspace else []
        card_names = [row.number_card_name for row in workspace.number_cards] if workspace else []
        missing_charts = [name for name in chart_names if not frappe.db.exists("Dashboard Chart", name)]
        missing_cards = [name for name in card_names if not frappe.db.exists("Number Card", name)]
        blocks = json.loads(workspace.content or "[]") if workspace else []
        block_types = [block.get("type") for block in blocks]
        expected = ["shortcut"] * min(len(workspace.shortcuts), 6) + ["chart"] * 2 + ["number_card"] * 3 if workspace else []
        data = {
            "workspace": workspace_name,
            "database_sidebar_items": len(sidebar.items) if sidebar else 0,
            "boot_sidebar_items": len(boot_items),
            "boot_first_label": boot_items[0].get("label") if boot_items else None,
            "charts": len(chart_names),
            "number_cards": len(card_names),
            "missing_charts": missing_charts,
            "missing_number_cards": missing_cards,
        }
        section_positions = [i for i, row in enumerate(boot_items) if row.get("type") == "Section Break"]
        section_layout_ok = all(
            i + 1 < len(boot_items) and boot_items[i + 1].get("child")
            for i in section_positions
        )
        data["section_layout_ok"] = section_layout_ok
        data["ok"] = bool(
            workspace and sidebar and 2 <= len(boot_items) <= 24
            and data["boot_first_label"] == "Home"
            and section_layout_ok
            and len(chart_names) == 2 and len(card_names) == 3
            and not missing_charts and not missing_cards
            and block_types[:len(expected)] == expected
        )
        result["modules"][module] = data
        result["ok"] = result["ok"] and data["ok"]
    print(frappe.as_json(result, indent=2))
    return result
