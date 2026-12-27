"""Public, permission-safe presentation switches for Desk pages.

The Experience Settings Single DocType is canonical. Widget layout overrides
remain in Experience Profile and Widget Definition; no parallel configuration.
"""
from __future__ import annotations

import frappe
from frappe.utils import cint

PAGE_FIELDS = {
    "executive-brief": ("enable_executive_brief", "executive_show_attention"),
    "my-work-center": ("enable_my_work", "my_work_show_workflow", "my_work_show_tasks", "my_work_show_overdue", "my_work_show_alerts", "my_work_show_recent", "my_work_show_actions", "my_work_show_current_user_documents", "my_work_show_owned_drafts"),
    "experience-preview": ("enable_experience_preview", "preview_show_profiles", "preview_show_navigation", "preview_show_widgets", "preview_allow_draft"),
}
SHARED_FIELDS = ("page_refresh_seconds", "page_default_period", "page_use_theme", "page_card_columns", "page_density")
DEFAULTS = {
    "page_refresh_seconds": 300, "page_default_period": "This Month", "page_use_theme": 1,
    "page_card_columns": 4, "page_density": "Inherit", "preview_allow_draft": 0,
    "executive_show_analytics": 0,
}

def effective_page_settings(page):
    """Return only approved display controls, never privileged raw settings."""
    if frappe.session.user == "Guest":
        frappe.throw("Sign in required", frappe.PermissionError)
    if page not in PAGE_FIELDS:
        frappe.throw("Unsupported page", frappe.ValidationError)
    names = PAGE_FIELDS[page] + SHARED_FIELDS
    meta = frappe.get_meta("Experience Settings")
    valid = [name for name in names if meta.has_field(name)]
    values = {name: frappe.db.get_single_value("Experience Settings", name) for name in valid}
    result = {}
    for name in names:
        default = DEFAULTS.get(name, 1 if name.startswith(("enable_", "executive_show_", "my_work_show_", "preview_show_")) else None)
        value = values.get(name)
        if value is None:
            value = default
        if name.startswith(("enable_", "executive_show_", "my_work_show_", "preview_show_", "page_use_theme")):
            value = bool(cint(value))
        result[name] = value
    if page == "executive-brief":
        result["executive_show_metrics"] = False
        result["executive_show_analytics"] = False
    result["page_refresh_seconds"] = max(60, min(3600, cint(result["page_refresh_seconds"] or 300)))
    result["page_card_columns"] = max(1, min(4, cint(result["page_card_columns"] or 4)))
    return result

@frappe.whitelist()
def get_page_configuration(page):
    return {"page": page, "settings": effective_page_settings(page)}
