from __future__ import annotations

from copy import deepcopy
import frappe
from frappe.utils import cint, getdate, nowdate

from qorg.qorg.experience import EXPERIENCE_CONTRACT_VERSION
from qorg.qorg.experience.cache import (
    build_payload_cache_key, get_cached_payload, get_cache_ttl,
    get_config_version, set_cached_payload,
)
from qorg.qorg.experience.presets import get_preset_modules
from qorg.qorg.experience.service import resolve_experience_feature

SETTINGS = "Experience Settings"
PROFILE = "Experience Profile"


def _settings():
    return frappe.get_cached_doc(SETTINGS) if frappe.db.exists("DocType", SETTINGS) else None


def get_resolution_context(company=None, user=None, language=None, device_class=None, settings=None) -> dict:
    settings = settings or _settings()
    user = user or frappe.session.user
    roles = sorted(set(frappe.get_roles(user)))
    effective_language = language or getattr(frappe.local, "lang", None)
    if effective_language in {"ar", "Arabic"}: effective_language = "Arabic"
    elif effective_language: effective_language = "English"
    effective_device = device_class if device_class in {"Desktop", "Tablet", "Mobile"} else None
    if settings:
        if not cint(settings.enable_language_profiles): effective_language = None
        if not cint(settings.enable_device_profiles): effective_device = None
        elif not effective_device: effective_device = settings.default_device_class or "Desktop"
    return {
        "site": frappe.local.site, "company": company, "user": user, "roles": roles,
        "language": effective_language, "device_class": effective_device,
        "config_version": get_config_version(),
    }


def _date_active(row) -> bool:
    today = getdate(nowdate())
    return not ((row.get("effective_from") and getdate(row.effective_from) > today) or (row.get("effective_to") and getdate(row.effective_to) < today))


def _assignment_maps(names: list[str]):
    users, roles = {}, {}
    if not names: return users, roles
    for row in frappe.get_all("Experience Profile User", filters={"parent": ["in", names], "parenttype": PROFILE}, fields=["parent", "user"]):
        if row.user: users.setdefault(row.parent, set()).add(row.user)
    for row in frappe.get_all("Experience Profile Role", filters={"parent": ["in", names], "parenttype": PROFILE}, fields=["parent", "role"]):
        if row.role: roles.setdefault(row.parent, set()).add(row.role)
    return users, roles


def _candidate_score(row, *, context, users_by_profile, roles_by_profile):
    if row.get("status") != "Active" or not cint(row.get("enabled")) or not _date_active(row): return None
    if row.get("language") not in (None, "", "Any") and row.language != context.get("language"): return None
    if row.get("device_class") not in (None, "", "Any") and row.device_class != context.get("device_class"): return None
    profile_users = users_by_profile.get(row.name, set())
    profile_roles = roles_by_profile.get(row.name, set())
    if profile_users:
        if context["user"] not in profile_users: return None
        specificity = 400
    elif profile_roles:
        if not set(context["roles"]).intersection(profile_roles): return None
        specificity = 300
    elif row.company:
        if row.company != context.get("company"): return None
        specificity = 200
    elif row.is_site_default:
        specificity = 100
    else: return None
    if row.company and row.company != context.get("company"): return None
    return (specificity, cint(row.priority), str(row.modified or ""), row.name)


def _default_profile_valid(row, *, context, users_by_profile, roles_by_profile):
    if row.get("status") != "Active" or not cint(row.get("enabled")) or not _date_active(row): return False
    if row.get("language") not in (None, "", "Any") and row.language != context.get("language"): return False
    if row.get("device_class") not in (None, "", "Any") and row.device_class != context.get("device_class"): return False
    if row.company and row.company != context.get("company"): return False
    profile_users = users_by_profile.get(row.name, set())
    profile_roles = roles_by_profile.get(row.name, set())
    if profile_users and context["user"] not in profile_users: return False
    if profile_roles and not set(context["roles"]).intersection(profile_roles): return False
    return True


def _candidate_rows():
    return frappe.get_all(PROFILE, filters={"enabled": 1, "status": "Active"}, fields=[
        "name", "company", "is_site_default", "priority", "effective_from", "effective_to",
        "status", "enabled", "language", "device_class", "modified",
    ])


def resolve_profile_name(company=None, user=None, language=None, device_class=None, *, context=None) -> str | None:
    settings = _settings()
    if not settings or not cint(settings.enabled): return None
    context = context or get_resolution_context(company, user, language, device_class, settings)
    candidates = _candidate_rows()
    users_map, roles_map = _assignment_maps([row.name for row in candidates])
    ranked = [(score, row.name) for row in candidates if (score := _candidate_score(row, context=context, users_by_profile=users_map, roles_by_profile=roles_map))]
    if ranked:
        ranked.sort(key=lambda item: item[0], reverse=True)
        return ranked[0][1]
    default_name = settings.default_profile
    if default_name:
        row = next((candidate for candidate in candidates if candidate.name == default_name), None)
        if row and _default_profile_valid(row, context=context, users_by_profile=users_map, roles_by_profile=roles_map): return default_name
    return None


def _profile_chain(profile, max_depth=5):
    chain, seen, current = [profile], {profile.name}, profile
    while current.get("inherits_from"):
        if len(chain) >= max_depth: frappe.throw(f"Experience Profile inheritance cannot exceed {max_depth} levels.")
        parent = current.inherits_from
        if parent in seen: frappe.throw("Experience Profile inheritance contains a cycle.")
        seen.add(parent); current = frappe.get_doc(PROFILE, parent); chain.append(current)
    chain.reverse(); return chain


def _effective_rows(chain, fieldname):
    rows = None
    for profile in chain:
        own = list(profile.get(fieldname) or [])
        if own: rows = own
    return rows


def _effective_value(chain, fieldname, fallback=None):
    value = fallback
    for profile in chain:
        candidate = profile.get(fieldname)
        if candidate not in (None, ""): value = candidate
    return value


def _workspace_allowed(workspace):
    return not workspace or (frappe.db.exists("Workspace", workspace) and frappe.has_permission("Workspace", ptype="read", doc=workspace))


def _section_visible(profile_value, global_value):
    return True if profile_value == "Show" else False if profile_value == "Hide" else bool(cint(global_value))


def _base(settings, company):
    return {
        "contract_version": EXPERIENCE_CONTRACT_VERSION, "config_version": get_config_version(),
        "enabled": bool(settings and cint(settings.enabled)), "safe_fallback": True if not settings else bool(cint(settings.safe_fallback)),
        "company": company, "profile": None,
        "presentation": {"density": "Comfortable", "theme_mode": "System", "card_variant": "Standard", "mobile_layout": "Responsive Grid", "show_mobile_navigation": True},
        "landing_workspace": None, "modules": [], "attention_providers": None,
        "sections": {"company_selector": bool(settings and cint(settings.show_company_selector)), "quick_actions": bool(settings and cint(settings.show_quick_actions)), "open_items": bool(settings and cint(settings.show_open_items)), "attention": bool(settings and cint(settings.show_attention_center))},
    }


def _build_effective(settings, context, profile_name=None):
    base = _base(settings, context.get("company"))
    if not base["enabled"]: return base
    name = profile_name or resolve_profile_name(context=context)
    if profile_name and not frappe.db.exists(PROFILE, profile_name): frappe.throw("Experience Profile does not exist.")
    if not name: return base
    profile = frappe.get_doc(PROFILE, name)
    chain = _profile_chain(profile, max(1, min(cint(settings.max_inheritance_depth or 5), 10)))
    inherited_modules = _effective_rows(chain, "modules")
    source_modules = inherited_modules if inherited_modules is not None else get_preset_modules(_effective_value(chain, "preset", "Custom"))
    modules = []
    for source in source_modules:
        data = source if isinstance(source, dict) else source.as_dict()
        if not cint(data.get("enabled", 1)): continue
        workspace = data.get("workspace")
        if not _workspace_allowed(workspace): continue
        feature_key = data.get("feature_key")
        if feature_key and not resolve_experience_feature(feature_key, context.get("company")).get("enabled"): continue
        modules.append({"key": data.get("module_key"), "label": data.get("label") or workspace or data.get("module_key"), "workspace": workspace, "route": f"/desk/{frappe.scrub(workspace)}" if workspace else None, "sequence": cint(data.get("sequence")), "show_on_mobile": bool(cint(data.get("show_on_mobile"))), "feature_key": feature_key})
    modules.sort(key=lambda row: (row["sequence"], row["label"]))
    journey_rows = _effective_rows(chain, "journey_profiles")
    journey_profiles = [row if isinstance(row, dict) else row.as_dict() for row in (journey_rows or []) if cint((row if isinstance(row, dict) else row.as_dict()).get("enabled", 1))]
    provider_mode = _effective_value(chain, "attention_provider_mode", "Inherit")
    if provider_mode == "Disable All":
        providers = []
    elif provider_mode == "Use Configured Rows":
        provider_rows = list(chain[-1].get("attention_providers") or [])
        providers = [{"key": row.provider_key, "sequence": cint(row.sequence), "limit": cint(row.item_limit)} for row in sorted((row for row in provider_rows if cint(row.enabled)), key=lambda row: (cint(row.sequence), row.provider_key))]
    else:
        inherited_rows = None
        for ancestor in reversed(chain[:-1]):
            if ancestor.get("attention_provider_mode") == "Disable All": inherited_rows = []; break
            if ancestor.get("attention_provider_mode") == "Use Configured Rows": inherited_rows = list(ancestor.get("attention_providers") or []); break
        providers = None if inherited_rows is None else [{"key": row.provider_key, "sequence": cint(row.sequence), "limit": cint(row.item_limit)} for row in sorted((row for row in inherited_rows if cint(row.enabled)), key=lambda row: (cint(row.sequence), row.provider_key))]
    base.update({
        "profile": profile.name, "preset": _effective_value(chain, "preset", "Custom"), "profile_chain": [row.name for row in chain],
        "landing_workspace": _effective_value(chain, "landing_workspace") if _workspace_allowed(_effective_value(chain, "landing_workspace")) else None,
        "presentation": {"density": _effective_value(chain, "density", "Comfortable"), "theme_mode": _effective_value(chain, "theme_mode", "System"), "card_variant": _effective_value(chain, "card_variant", "Standard"), "mobile_layout": _effective_value(chain, "mobile_layout", "Responsive Grid"), "show_mobile_navigation": bool(cint(_effective_value(chain, "show_mobile_navigation", 1)))},
        "sections": {"company_selector": _section_visible(_effective_value(chain, "show_company_selector", "Use Global"), settings.show_company_selector), "quick_actions": _section_visible(_effective_value(chain, "show_quick_actions", "Use Global"), settings.show_quick_actions), "open_items": _section_visible(_effective_value(chain, "show_open_items", "Use Global"), settings.show_open_items), "attention": _section_visible(_effective_value(chain, "show_attention_center", "Use Global"), settings.show_attention_center)},
        "modules": modules, "attention_providers": providers, "journey_profiles": journey_profiles,
    })
    return base


def get_effective_experience(company=None, user=None, language=None, device_class=None, profile_name=None, use_cache=True):
    if company and (not frappe.db.exists("Company", company) or not frappe.has_permission("Company", ptype="read", doc=company)): frappe.throw("Not permitted for this Company.", frappe.PermissionError)
    settings = _settings(); context = get_resolution_context(company, user, language, device_class, settings)
    if profile_name: return _build_effective(settings, context, profile_name)
    key = build_payload_cache_key(company=company, user=context["user"], roles=context["roles"], language=context["language"], device_class=context["device_class"], version=context["config_version"])
    if use_cache and (cached := get_cached_payload(key)) is not None: return deepcopy(cached)
    payload = _build_effective(settings, context)
    if use_cache: set_cached_payload(key, payload, get_cache_ttl(settings))
    return payload
