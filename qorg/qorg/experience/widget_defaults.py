"""Idempotent default Widget Definition records for existing registry keys."""
from __future__ import annotations

import frappe
from qorg.qorg.experience.widget_registry import BUILTINS

VALID_TYPES = {"Metric", "List", "Attention", "Action", "Journey", "Document Summary", "Module Counter"}
VALID_PLACEMENTS = {"Overview", "Executive Brief", "Document Context", "Attention Center", "Journey Rail", "My Work Center", "Experience Preview"}
VALID_REFRESH = {"On Load", "Manual", "Every 5 Minutes", "Every 15 Minutes", "Hourly"}


def default_widget_records():
    """Pure definitions suitable for tests and migration diagnostics."""
    records = []
    for key, value in BUILTINS.items():
        kind = value["type"]
        placement = value["placement"]
        refresh = value["refresh"]
        if kind not in VALID_TYPES or placement not in VALID_PLACEMENTS or refresh not in VALID_REFRESH:
            raise ValueError(f"Invalid built-in widget definition: {key}")
        records.append({
            "doctype": "Widget Definition", "widget_key": key,
            "label": value["label"], "widget_type": kind,
            "enabled": 1, "provider_method": value["provider"],
            "permission_mode": "Current User", "placement": placement,
            "interaction": value["interaction"], "refresh_policy": refresh,
            "stale_after_seconds": max(60, int(value.get("stale_after") or 900)),
            "definition": value["definition"],
            "surfaces": ",".join(value.get("surfaces") or ()),
            "device_classes": "Desktop,Tablet,Mobile",
        })
    return records


def provision_widget_definitions():
    if not frappe.db.exists("DocType", "Widget Definition"):
        return
    for values in default_widget_records():
        if frappe.db.exists("Widget Definition", values["widget_key"]):
            continue
        frappe.get_doc(values).insert(ignore_permissions=True)


def provision_indicator_definitions():
    """Create missing configured KPI definitions without changing existing records."""
    if not frappe.db.exists("DocType", "Widget Definition"):
        return
    from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
    for definition in KPI_DEFINITIONS:
        key = definition["key"]
        if key in BUILTINS or frappe.db.exists("Widget Definition", key):
            continue
        frappe.get_doc({"doctype": "Widget Definition", "widget_key": key,
            "label": definition["label"], "widget_type": "Metric", "enabled": 1,
            "provider_method": "qorg.qorg.experience.executive_brief.get_executive_brief",
            "permission_mode": "Current User", "placement": "Executive Brief",
            "interaction": "Route", "refresh_policy": "On Load",
            "stale_after_seconds": 900, "definition": definition["definition"],
            "surfaces": "executive-brief", "device_classes": "Desktop,Tablet,Mobile",
            "metric_source_doctype": definition["doctype"]}).insert(ignore_permissions=True)
