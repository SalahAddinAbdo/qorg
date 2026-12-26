from __future__ import annotations

import frappe
from frappe.utils import cint

from qorg.qorg.enterprise_foundation.features import resolve_feature_state
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
from qorg.qorg.experience import EXPERIENCE_CONTRACT_VERSION
from qorg.qorg.experience.registry import get_feature_definition, get_registry, validate_registry


def _company_allowed(company: str | None) -> bool:
    if not company:
        return True
    if not frappe.db.exists("Company", company):
        return False
    return bool(frappe.has_permission("Company", ptype="read", doc=company))


def _resolve_source(definition: dict, company: str | None) -> dict:
    source = definition["source"]
    source_type = source["type"]
    if source_type == "feature_row":
        resolved = resolve_feature_state(company, source["key"])
        return {
            "enabled": bool(resolved.get("enabled")),
            "mode": resolved.get("operating_mode"),
            "source": resolved.get("source"),
            "configuration": resolved.get("configuration") or {},
        }
    if source_type == "company_field":
        value = get_company_effective_setting(
            source["fieldname"], company,
            global_doctype=source.get("global_doctype"),
            global_fieldname=source.get("global_fieldname"),
            default=source.get("default", 0),
        )
        if isinstance(value, str) and value.strip().lower() in {"enabled", "disabled"}:
            enabled = value.strip().lower() == "enabled"
        else:
            enabled = bool(cint(value))
        return {"enabled": enabled, "mode": None, "source": "company_field", "configuration": {}}
    if source_type == "single_field":
        doctype = source["doctype"]
        value = source.get("default", 0)
        if frappe.db.exists("DocType", doctype):
            value = frappe.db.get_single_value(doctype, source["fieldname"], cache=True)
        return {"enabled": bool(cint(value)), "mode": None, "source": "site_single", "configuration": {}}
    return {"enabled": False, "mode": None, "source": "invalid", "configuration": {}}


def resolve_experience_feature(feature_key: str, company: str | None = None, _stack=None) -> dict:
    definition = get_feature_definition(feature_key)
    if not definition:
        return {"key": feature_key, "enabled": False, "available": False, "fallback": "Standard Only", "diagnostics": ["Unknown feature key."]}
    if not _company_allowed(company):
        frappe.throw("Not permitted for this Company.", frappe.PermissionError)
    stack = set(_stack or ())
    if feature_key in stack:
        return {"key": feature_key, "enabled": False, "available": False, "fallback": definition["fallback"], "diagnostics": ["Circular feature dependency."]}
    stack.add(feature_key)
    diagnostics = []
    missing = [dt for dt in definition.get("required_doctypes") or () if not frappe.db.exists("DocType", dt)]
    if missing:
        diagnostics.append("Missing DocTypes: " + ", ".join(missing))
    dependency_states = {}
    for dependency in definition.get("dependencies") or ():
        state = resolve_experience_feature(dependency, company, stack)
        dependency_states[dependency] = bool(state.get("enabled"))
        if not state.get("enabled"):
            diagnostics.append(f"Dependency disabled: {dependency}")
    resolved = _resolve_source(definition, company)
    available = not missing
    enabled = bool(resolved["enabled"] and available and all(dependency_states.values()))
    return {
        "key": feature_key,
        "label": definition["label"],
        "enabled": enabled,
        "configured_enabled": bool(resolved["enabled"]),
        "available": available,
        "scope": definition["scope"],
        "mode": resolved.get("mode"),
        "source": resolved.get("source"),
        "fallback": definition["fallback"],
        "surfaces": list(definition.get("surfaces") or ()),
        "journey_stages": list(definition.get("journey_stages") or ()),
        "dependencies": dependency_states,
        "configuration": resolved.get("configuration") or {},
        "diagnostics": diagnostics,
    }


def get_experience_feature_map(company: str | None = None) -> dict:
    if validate_registry():
        frappe.log_error("\n".join(validate_registry()), "Enhanced Experience Registry Validation")
    return {
        "contract_version": EXPERIENCE_CONTRACT_VERSION,
        "company": company,
        "features": {
            key: resolve_experience_feature(key, company)
            for key in get_registry()
        },
    }
