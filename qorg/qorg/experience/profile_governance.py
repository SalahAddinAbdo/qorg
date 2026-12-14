"""Read-only profile preview, validation and provider health reporting."""
from __future__ import annotations

import frappe
from qorg.qorg.experience.page_access import validate_company
from frappe import _

from qorg.qorg.experience.attention import get_provider_registry
from qorg.qorg.experience.diagnostics import build_profile_diagnostics
from qorg.qorg.experience.presets import get_presets
from qorg.qorg.experience.profile_service import get_effective_experience, get_resolution_context
from qorg.qorg.experience.page_configuration import effective_page_settings
from qorg.qorg.experience.widget_registry import resolve_widgets


def _workspace_health(modules):
    rows = []
    for module in modules or []:
        workspace = module.get("workspace")
        rows.append({
            "module_key": module.get("key") or module.get("module_key"),
            "workspace": workspace,
            "exists": bool(not workspace or frappe.db.exists("Workspace", workspace)),
            "permitted": bool(not workspace or frappe.has_permission("Workspace", "read", workspace)),
        })
    return rows


def _safe_provider_limit(value):
    try:
        return max(0, min(100, int(value or 0)))
    except (TypeError, ValueError, OverflowError):
        return 0


def _provider_health(providers):
    registry = get_provider_registry()
    rows = []
    for provider in providers or []:
        key = provider.get("key") or provider.get("provider_key")
        rows.append({
            "key": key,
            "registered": key in registry,
            "enabled": bool(provider.get("enabled", True)),
            "limit": _safe_provider_limit(provider.get("limit") or provider.get("item_limit")),
        })
    return rows


PAGE_SURFACES = (
    ("executive-brief", "Executive Brief"),
    ("my-work-center", "My Work Center"),
    ("experience-preview", "Experience Preview"),
)


def _page_health(*, company, user, language, device_class, profile=None):
    """Read-only view of actual configuration, not an impersonation or a draft."""
    rows = []
    for page_name, label in PAGE_SURFACES:
        settings = effective_page_settings(page_name)
        enabled_key = {
            "executive-brief": "enable_executive_brief",
            "my-work-center": "enable_my_work",
            "experience-preview": "enable_experience_preview",
        }[page_name]
        widgets = resolve_widgets(surface=page_name, user=user, company=company,
                                  language=language, device_class=device_class, profile=profile)
        rows.append({
            "page": page_name, "label": label,
            "enabled": bool(settings.get(enabled_key, True)),
            "settings": settings,
            "widgets": [{"key": w.get("widget_key"), "label": w.get("label"),
                         "source": w.get("source"), "type": w.get("type")}
                        for w in widgets],
            "widget_count": len(widgets),
        })
    return rows


def build_preview(*, company=None, user=None, language=None, device_class=None, profile_name=None):
    user = user or frappe.session.user
    if user == "Guest":
        frappe.throw(_("Please sign in to preview the experience."), frappe.PermissionError)
    context = get_resolution_context(company=company, user=user, language=language, device_class=device_class)
    effective = get_effective_experience(
        company=company,
        user=user,
        language=language,
        device_class=device_class,
        profile_name=profile_name,
        use_cache=False,
    )
    diagnostics = build_profile_diagnostics(
        company=company,
        user=user,
        language=language,
        device_class=device_class,
        profile_name=profile_name,
    )
    page_settings = effective_page_settings("experience-preview")
    if not page_settings.get("enable_experience_preview", True):
        return {"disabled": True, "page_settings": page_settings}
    workspace_health = _workspace_health(effective.get("modules"))
    provider_health = _provider_health(effective.get("attention_providers"))
    valid = diagnostics.get("ok", False) and all(row["exists"] and row["permitted"] for row in workspace_health) and all(row["registered"] for row in provider_health)
    return {
        "contract_version": "experience-profile-preview-v1",
        "page_settings": page_settings,
        "page_health": _page_health(company=company, user=user, language=language,
                                    device_class=device_class, profile=effective.get("profile")),
        "context": context,
        "effective": effective,
        "diagnostics": diagnostics,
        "workspace_health": workspace_health,
        "provider_health": provider_health,
        "safe_fallback": {
            "available": True,
            "mode": "Frappe Standard",
            "reason": None if valid else "Profile validation requires review; native Frappe surfaces remain available.",
        },
        "valid": valid,
    }


@frappe.whitelist()
def preview_effective_experience(company=None, user=None, language=None, device_class=None, profile_name=None):
    if (user and user != frappe.session.user) or profile_name:
        frappe.only_for("System Manager")
    company = validate_company(company, frappe.session.user)
    return build_preview(company=company, user=user, language=language, device_class=device_class, profile_name=profile_name)


@frappe.whitelist()
def get_profile_presets():
    frappe.only_for("System Manager")
    return {"presets": get_presets(), "permission_effect": "None"}
