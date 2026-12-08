from __future__ import annotations

import frappe

from qorg.qorg.experience.profile_service import get_effective_experience, resolve_profile_name


def build_profile_diagnostics(*, company=None, user=None, language=None, device_class=None, profile_name=None) -> dict:
    user = user or frappe.session.user
    selected = profile_name or resolve_profile_name(company, user, language, device_class)
    payload = get_effective_experience(company, user, language, device_class, profile_name=profile_name)
    checks = [
        {"key": "master_switch", "ok": bool(payload.get("enabled")), "message": "Enhanced Experience is enabled." if payload.get("enabled") else "Enhanced Experience is disabled."},
        {"key": "profile_selected", "ok": bool(selected), "message": f"Resolved profile: {selected}" if selected else "No matching profile; standard fallback applies."},
        {"key": "safe_fallback", "ok": bool(payload.get("safe_fallback")), "message": "Standard Frappe fallback is enabled." if payload.get("safe_fallback") else "Safe fallback is disabled."},
        {"key": "module_access", "ok": bool(payload.get("modules")), "message": f"{len(payload.get('modules') or [])} permitted modules resolved."},
    ]
    return {
        "context": {"company": company, "user": user, "language": language, "device_class": device_class},
        "selected_profile": selected,
        "profile_chain": payload.get("profile_chain") or [],
        "checks": checks,
        "ok": all(row["ok"] for row in checks[:3]),
        "preview": payload,
    }
