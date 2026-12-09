"""Read-only profile preview, validation and provider health reporting."""
from __future__ import annotations

import frappe
from frappe import _

from qorg.qorg.experience.attention import get_provider_registry
from qorg.qorg.experience.diagnostics import build_profile_diagnostics
from qorg.qorg.experience.presets import get_presets
from qorg.qorg.experience.profile_service import get_effective_experience, get_resolution_context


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


def _provider_health(providers):
    registry = get_provider_registry()
    rows = []
    for provider in providers or []:
        key = provider.get("key") or provider.get("provider_key")
        rows.append({
            "key": key,
            "registered": key in registry,
            "enabled": bool(provider.get("enabled", True)),
            "limit": int(provider.get("limit") or provider.get("item_limit") or 0),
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
    workspace_health = _workspace_health(effective.get("modules"))
    provider_health = _provider_health(effective.get("attention_providers"))
    valid = diagnostics.get("ok", False) and all(row["exists"] and row["permitted"] for row in workspace_health) and all(row["registered"] for row in provider_health)
    return {
        "contract_version": "experience-profile-preview-v1",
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
    if user and user != frappe.session.user:
        frappe.only_for("System Manager")
    return build_preview(company=company, user=user, language=language, device_class=device_class, profile_name=profile_name)


@frappe.whitelist()
def get_profile_presets():
    frappe.only_for("System Manager")
    return {"presets": get_presets(), "permission_effect": "None"}
