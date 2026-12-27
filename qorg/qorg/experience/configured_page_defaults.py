"""Fresh-install starter rows only; never regenerate rows removed by an administrator."""
from __future__ import annotations


def initial_rows():
    return {
        "executive_page_metrics": [
            {"label": name, "registered_indicator": name, "enabled": 1,
             "card_design": "Summary Card", "click_action": "Open Filtered List"}
            for name in ("Active Projects", "Open Purchase Orders", "Outstanding Sales Invoices",
                         "Open Asset Incidents", "Pending Travel Settlements", "Open Training Follow-ups")
        ],
        "my_work_page_metrics": [
            {"label": name, "registered_indicator": name, "enabled": 1,
             "card_design": "Summary Card", "click_action": "Open Filtered List"}
            for name in ("All Open Work", "Overdue Work", "Pending Approvals", "Assigned Tasks",
                         "Under My Responsibility", "My Draft Documents")
        ],
    }


def provision_fresh_page_rows():
    import frappe
    if not frappe.db.exists("DocType", "Experience Settings"):
        return
    doc = frappe.get_single("Experience Settings")
    changed = False
    for field, rows in initial_rows().items():
        if doc.get(field) or doc.get(field.replace("_metrics", "_metrics_mode")) == "Hide":
            continue
        for row in rows:
            doc.append(field, row)
        changed = True
    if changed:
        doc.save(ignore_permissions=True)
