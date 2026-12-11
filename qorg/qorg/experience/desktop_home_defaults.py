"""One-time, repository-managed defaults for the enhanced Frappe Desktop Home."""

import frappe

SETTINGS = "Q Org Design System Settings"
DEFAULTS_VERSION = 3
DESKTOP_HOME_DEFAULTS = {
    "desktop_home_enabled": 1,
    "desktop_home_layout": "Executive",
    "desktop_home_backdrop": "Silk",
    "desktop_home_color_strength": "Subtle",
    "desktop_home_show_photo": 1,
    "desktop_home_show_company": 1,
    "desktop_home_show_search": 1,
    "desktop_home_hide_navbar_search": 0,
    "desktop_home_show_attention": 0,
    "desktop_home_metric_limit": 4,
    "desktop_home_show_quick_actions": 1,
    "desktop_home_quick_action_limit": 6,
    "desktop_home_app_columns": 5,
    "desktop_home_tablet_columns": 3,
    "desktop_home_mobile_columns": 2,
}


def provision_desktop_home_defaults():
    """Apply v1 defaults exactly once, preserving later administrator choices."""
    if not frappe.db.exists("DocType", SETTINGS):
        return

    doc = frappe.get_single(SETTINGS)
    current_version = int(doc.get("desktop_home_defaults_version") or 0)
    if current_version >= DEFAULTS_VERSION:
        return

    if current_version == 0:
        for fieldname, value in DESKTOP_HOME_DEFAULTS.items():
            doc.set(fieldname, value)
    elif current_version < 2:
        # v2 desktop composition: restore the navbar and keep My Work optional.
        doc.set("desktop_home_hide_navbar_search", 0)
        doc.set("desktop_home_show_attention", 0)
        doc.set("desktop_home_app_columns", 5)
    if current_version < 3:
        # v3 wires every Desktop Home setting without resetting administrator choices.
        doc.set("desktop_home_defaults_version", 3)
    doc.set("desktop_home_defaults_version", DEFAULTS_VERSION)
    doc.flags.ignore_permissions = True
    doc.save()
