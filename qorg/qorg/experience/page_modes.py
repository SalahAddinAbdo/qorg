"""Canonical page content modes. No persisted settings or migrations required."""
MODES = ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide')

def visibility(mode):
    mode = mode if mode in MODES else 'Extend Defaults'
    return {'native': mode in ('Extend Defaults', 'Defaults Only'),
            'configured': mode in ('Extend Defaults', 'Configured Only')}


def normalize_legacy_metric_modes():
    import frappe
    if not frappe.db.exists("DocType", "Experience Settings"):
        return
    for prefix in ("executive", "my_work", "preview"):
        field = f"{prefix}_page_metrics_mode"
        value = frappe.db.get_single_value("Experience Settings", field)
        if value in ("Extend Defaults", "Defaults Only"):
            frappe.db.set_single_value("Experience Settings", field, "Configured Only")
    frappe.clear_cache(doctype="Experience Settings")
