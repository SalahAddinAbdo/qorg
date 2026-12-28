"""Neutralize exact historical factory preset identities without merging records."""
import frappe


def execute():
    doctype = "Design Preset"
    if not frappe.db.exists("DocType", doctype):
        return
    for name in ("Comfortable", "Compact"):
        # A former patch sometimes copied the spaced record into the unspaced
        # record. Existing duplicates must not be merged or deleted blindly.
        for legacy in ("QOrg " + name, "Q Org " + name):
            if not frappe.db.exists(doctype, legacy):
                continue
            target = name
            if frappe.db.exists(doctype, target):
                target = name + (" (Legacy Preset)" if legacy.startswith("Q Org ") else " (Previous Preset)")
            if frappe.db.exists(doctype, target):
                frappe.throw(f"Cannot rename Design Preset {legacy}: {target} already exists.")
            frappe.rename_doc(doctype, legacy, target, force=True,
                              ignore_permissions=True, rebuild_search=False, show_alert=False)
    # Replace only the previous factory login strings. Keep organisation-specific values.
    settings = "Design System Settings"
    if frappe.db.exists("DocType", settings):
        for field, old, new in (
            ("login_visual_title", "Q Org", "Enterprise Management"),
            ("login_footer_text", "Q Org Enterprise Platform", "Enterprise Management Platform"),
        ):
            if frappe.get_meta(settings).has_field(field) and frappe.db.get_single_value(settings, field) == old:
                frappe.db.set_single_value(settings, field, new)
        if frappe.db.exists("DocType", "Login Slide"):
            frappe.db.set_value("Login Slide", {"parenttype": settings, "parent": settings, "title": "Q Org"},
                                "title", "Enterprise Management", update_modified=False)
