from __future__ import annotations

import frappe

from qorg.qorg.experience.service import get_experience_feature_map, resolve_experience_feature


def _require_authenticated_user():
    if frappe.session.user == "Guest":
        frappe.throw("Authentication required.", frappe.PermissionError)


def _require_system_manager():
    _require_authenticated_user()
    if "System Manager" not in frappe.get_roles(frappe.session.user):
        frappe.throw("System Manager role required.", frappe.PermissionError)


@frappe.whitelist()
def get_features(company: str | None = None):
    _require_system_manager()
    return get_experience_feature_map(company)


@frappe.whitelist()
def get_feature(feature_key: str, company: str | None = None):
    _require_system_manager()
    return resolve_experience_feature(feature_key, company)


@frappe.whitelist()
def get_effective_experience(company: str | None = None, language: str | None = None, device_class: str | None = None):
    _require_authenticated_user()
    from qorg.qorg.experience.home_service import get_home_payload
    return get_home_payload(company=company, language=language, device_class=device_class)


@frappe.whitelist()
def get_available_project_journeys(project: str):
    _require_authenticated_user()
    from qorg.qorg.experience.journeys import available_project_journeys
    return available_project_journeys(project)


@frappe.whitelist()
def get_project_journey(project: str, cycle: str = "Procurement"):
    _require_authenticated_user()
    from qorg.qorg.experience.journeys import get_project_journey as resolve
    return resolve(project, cycle)


@frappe.whitelist()
def preview_profile(company: str | None = None, user: str | None = None, language: str | None = None, device_class: str | None = None, profile_name: str | None = None, record_validation: int = 0):
    _require_system_manager()
    from frappe.utils import now_datetime
    from qorg.qorg.experience.diagnostics import build_profile_diagnostics
    result = build_profile_diagnostics(company=company, user=user, language=language, device_class=device_class, profile_name=profile_name)
    if int(record_validation or 0) and profile_name and frappe.db.exists("Experience Profile", profile_name):
        frappe.db.set_value(
            "Experience Profile",
            profile_name,
            {
                "last_validated_on": now_datetime(),
                "validation_result": "Passed" if result.get("ok") else "Review Required",
            },
            update_modified=False,
        )
    return result


@frappe.whitelist()
def get_preset_template(preset: str):
    _require_system_manager()
    from qorg.qorg.experience.presets import get_preset_modules
    modules = get_preset_modules(preset)
    if preset != "Custom" and not modules:
        frappe.throw("Unknown Experience Profile preset.")
    return {"preset": preset, "modules": modules}


@frappe.whitelist()
def get_attention_items(company: str | None = None):
    _require_authenticated_user()
    from qorg.qorg.experience.attention import collect_attention
    from qorg.qorg.experience import attention_providers  # noqa: F401
    from qorg.qorg.experience.profile_service import get_effective_experience as resolve_experience
    experience = resolve_experience(company=company, user=frappe.session.user)
    provider_config = experience.get("attention_providers")
    if provider_config is None:
        provider_config = [{"key": key, "limit": 50} for key in ("todo", "workflow", "budget_alerts", "project_deliverables", "project_activities", "evaluation_assignments")]
    return collect_attention({"user": frappe.session.user, "company": company}, provider_config, limit=50)

@frappe.whitelist()
def get_default_profile_rows():
    _require_system_manager()
    from qorg.qorg.experience.provisioning import DEFAULT_PRESET, DEFAULT_PROVIDERS
    from qorg.qorg.experience.presets import get_preset_modules
    return {
        "preset": DEFAULT_PRESET,
        "modules": [row for row in get_preset_modules(DEFAULT_PRESET) if not row.get("workspace") or frappe.db.exists("Workspace", row.get("workspace"))],
        "attention_providers": [
            {"enabled": 1, "provider_key": key, "sequence": sequence, "item_limit": item_limit}
            for key, sequence, item_limit in DEFAULT_PROVIDERS
        ],
    }
