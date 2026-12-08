from __future__ import annotations

import frappe

from qorg.qorg.experience.cache import clear_experience_cache
from qorg.qorg.experience import attention_providers  # noqa: F401
from qorg.qorg.experience.presets import get_preset_modules

SETTINGS = "Experience Settings"
PROFILE = "Experience Profile"
DEFAULT_PROFILE_NAME = "Standard Organization Experience"
DEFAULT_PRESET = "Nonprofit and Grants"
DEFAULT_PROVIDERS = (
    ("todo", 10, 6),
    ("workflow", 20, 6),
    ("budget_alerts", 30, 6),
    ("project_deliverables", 40, 6),
    ("project_activities", 50, 6),
    ("evaluation_assignments", 60, 6),
)


def _workspace_exists(name: str | None) -> bool:
    return bool(name and frappe.db.exists("Workspace", name))


def _default_modules() -> list[dict]:
    rows = get_preset_modules(DEFAULT_PRESET)
    return [row for row in rows if _workspace_exists(row.get("workspace"))]


def _landing_workspace(modules: list[dict]) -> str | None:
    preferred = "Management Overview"
    if _workspace_exists(preferred):
        return preferred
    return modules[0]["workspace"] if modules else None


def _create_default_profile() -> str:
    modules = _default_modules()
    # Do not use frappe.new_doc here. During migrate it applies User Defaults,
    # including a default Company, which would incorrectly scope the site-default
    # profile and fail Experience Profile validation.
    doc = frappe.get_doc({
        "doctype": PROFILE,
        "profile_name": DEFAULT_PROFILE_NAME,
        "preset": DEFAULT_PRESET,
        "status": "Active",
        "enabled": 1,
        "priority": 100,
        "version": "1.0",
        "owner_user": "Administrator" if frappe.db.exists("User", "Administrator") else frappe.session.user,
        "company": None,
        "is_site_default": 1,
        "effective_from": None,
        "effective_to": None,
        "inherits_from": None,
        "language": "Any",
        "device_class": "Any",
        "landing_workspace": _landing_workspace(modules),
        "density": "Comfortable",
        "theme_mode": "System",
        "card_variant": "Elevated",
        "mobile_layout": "Responsive Grid",
        "show_mobile_navigation": 1,
        "show_company_selector": "Show",
        "show_quick_actions": "Show",
        "show_open_items": "Show",
        "show_attention_center": "Show",
        "attention_provider_mode": "Use Configured Rows",
        "change_note": "Initial professional experience defaults provisioned by the application.",
    })
    for row in modules:
        doc.append("modules", row)
    for key, sequence, item_limit in DEFAULT_PROVIDERS:
        doc.append("attention_providers", {
            "enabled": 1,
            "provider_key": key,
            "sequence": sequence,
            "item_limit": item_limit,
        })
    # Defensive normalization in case another app mutates new documents through hooks.
    doc.flags.qorg_provisioning_site_default = True
    doc.company = None
    doc.is_site_default = 1
    doc.insert(ignore_permissions=True)
    return doc.name


def _configure_settings(profile_name: str):
    settings = frappe.get_single(SETTINGS)
    settings.update({
        "enabled": 1,
        "default_profile": profile_name,
        "safe_fallback": 1,
        "diagnostics_enabled": 0,
        "cache_ttl": 120,
        "enable_language_profiles": 1,
        "enable_device_profiles": 1,
        "default_device_class": "Desktop",
        "max_inheritance_depth": 5,
        "show_company_selector": 1,
        "show_quick_actions": 1,
        "show_open_items": 1,
        "show_attention_center": 1,
    })
    settings.flags.ignore_permissions = True
    settings.save()


def provision_experience_defaults():
    """Provision first-install defaults without overwriting an existing Experience setup."""
    if not frappe.db.exists("DocType", SETTINGS) or not frappe.db.exists("DocType", PROFILE):
        return {"status": "metadata_unavailable"}
    existing_profiles = frappe.db.count(PROFILE)
    configured_profile = frappe.db.get_single_value(SETTINGS, "default_profile")
    if existing_profiles or configured_profile:
        return {"status": "preserved", "profiles": existing_profiles, "default_profile": configured_profile}
    profile_name = _create_default_profile()
    _configure_settings(profile_name)
    clear_experience_cache(doctype=SETTINGS, name=SETTINGS)
    return {"status": "created", "default_profile": profile_name}
