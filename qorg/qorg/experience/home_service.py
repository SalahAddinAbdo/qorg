from __future__ import annotations
from frappe.utils import now_datetime
import frappe
from qorg.qorg.design_system.api import (
    get_open_menu, get_quick_create_menu, _is_page_permitted, _get_permitted_report
)
from qorg.qorg.experience.profile_service import get_effective_experience
from qorg.qorg.experience.attention import collect_attention
from qorg.qorg.experience import attention_providers  # noqa: F401
from qorg.qorg.experience.snapshot import build_module_counters, build_role_snapshot
from qorg.qorg.experience.widget_registry import resolve_widgets, decorate
from qorg.qorg.experience.workspace_presentation import build_metric_rows


def get_permitted_companies() -> list[dict]:
    return frappe.get_list("Company", fields=["name", "company_name", "abbr"], order_by="company_name asc", limit_page_length=200)


def _safe_menu(builder, limit: int) -> list[dict]:
    try:
        payload = builder() or {}
        return list(payload.get("items") or [])[:limit]
    except (frappe.DoesNotExistError, frappe.PermissionError, frappe.ValidationError):
        return []


def _clamp_int(value, default: int, minimum: int, maximum: int) -> int:
    try:
        return max(minimum, min(maximum, int(value or default)))
    except (TypeError, ValueError):
        return default


def _doctype_label(doctype: str) -> str:
    return frappe._(frappe.db.get_value("DocType", doctype, "module") and doctype or doctype)


def _desktop_shortcuts(settings=None) -> list[dict]:
    settings = settings or frappe.get_cached_doc("Q Org Design System Settings")
    limit = _clamp_int(settings.get("desktop_home_quick_action_limit"), 6, 1, 12)
    items = []
    for row in settings.get("desktop_home_shortcuts") or []:
        if not row.get("enabled"):
            continue
        action = row.get("action_type") or "New Document"
        payload = _desktop_shortcut_payload(row, action)
        if payload:
            items.append(payload)
    items.sort(key=lambda item: (not item["favorite"], item["group"], item["sequence"], item["label"]))
    return items[:limit]


def _desktop_shortcut_payload(row, action: str) -> dict | None:
    reference = None
    default_icon = "add"
    label = row.get("display_label")
    if action in ("New Document", "Open List"):
        reference = row.get("reference_doctype")
        if not reference or not frappe.db.exists("DocType", reference):
            return None
        meta = frappe.get_meta(reference)
        permission = "create" if action == "New Document" else "read"
        if meta.istable or not frappe.has_permission(reference, permission):
            return None
        label = label or frappe._(reference)
        default_icon = "add" if action == "New Document" else "list"
    elif action == "Open Page":
        reference = row.get("page")
        if not reference or not _is_page_permitted(reference):
            return None
        label = label or frappe.db.get_value("Page", reference, "title") or reference
        default_icon = "folder-open"
    elif action == "Open Report":
        reference = row.get("report")
        report = _get_permitted_report(reference) if reference else None
        if not report:
            return None
        label = label or report.report_name or report.name
        default_icon = "chart"
    elif action == "Open Workspace":
        reference = row.get("workspace")
        if not reference or not frappe.db.exists("Workspace", reference):
            return None
        workspace = frappe.get_doc("Workspace", reference)
        if not frappe.has_permission("Workspace", "read", doc=workspace):
            return None
        label = label or workspace.label or workspace.name
        default_icon = "home"
    else:
        return None
    return {
        "action_type": action,
        "reference": reference,
        "label": label,
        "description": row.get("description") or label,
        "group": row.get("menu_group") or "",
        "icon": row.get("icon") or default_icon,
        "sequence": _clamp_int(row.get("sequence"), 10, 0, 9999),
        "favorite": bool(row.get("is_favorite")),
    }


def _desktop_home_settings(doc=None) -> dict:
    doc = doc or frappe.get_cached_doc("Q Org Design System Settings")
    keys = (
        "desktop_home_enabled", "desktop_home_layout", "desktop_home_backdrop",
        "desktop_home_color_strength", "desktop_home_show_photo", "desktop_home_show_company",
        "desktop_home_show_search", "desktop_home_hide_navbar_search", "desktop_home_show_attention",
        "desktop_home_metric_limit", "desktop_home_show_quick_actions", "desktop_home_quick_action_limit",
        "desktop_home_app_columns", "desktop_home_tablet_columns", "desktop_home_mobile_columns",
    )
    return {key: doc.get(key) for key in keys}


def get_home_payload(company=None, language=None, device_class=None) -> dict:
    experience = get_effective_experience(company=company, user=frappe.session.user, language=language, device_class=device_class)
    settings = frappe.get_cached_doc("Q Org Design System Settings")
    desktop_home = _desktop_home_settings(settings)
    desktop_metrics = build_metric_rows(settings.get("desktop_home_metrics") or [], settings=settings, limit=desktop_home.get("desktop_home_metric_limit") or 4, log_title="Desktop Home metric failed")
    base = {"companies": [], "quick_actions": [], "open_items": [], "attention": {"total": 0, "visible": 0, "counts": {}, "items": [], "diagnostics": []}, "desktop_metrics": desktop_metrics, "module_counters": {}, "role_snapshot": [], "desktop_home": desktop_home}
    if not experience.get("enabled"):
        experience.update(base);experience["widget_registry"]={"contract_version":"widget-contract-v1","widgets":[]};return experience
    provider_config = experience.get("attention_providers")
    if provider_config is None:
        provider_config=[{"key":key,"limit":6} for key in ("todo","workflow","budget_alerts","project_deliverables","project_activities","evaluation_assignments")]
    attention=collect_attention({"user":frappe.session.user,"company":company},provider_config,limit=12) if experience.get("sections",{}).get("attention") else {"total":0,"visible":0,"counts":{},"provider_counts":{},"all_items":[],"items":[],"diagnostics":[]}
    settings=frappe.get_cached_doc("Experience Settings")
    if not bool(settings.diagnostics_enabled and "System Manager" in frappe.get_roles(frappe.session.user)):attention["diagnostics"]=[]
    experience.update({"payload_schema":"qorg.overview.v2","generated_at":now_datetime(),"widget_registry":{"contract_version":"widget-contract-v1","widgets":resolve_widgets(surface="organization-overview",user=frappe.session.user,company=company,language=language,device_class=device_class)},"widget_states":{"overview_quick_actions":decorate("overview_quick_actions",_safe_menu(get_quick_create_menu,6)),"overview_open_items":decorate("overview_open_items",_safe_menu(get_open_menu,8)),"attention_center":decorate("attention_center",attention.get("items") or [])},"context":{"language":language,"device_class":device_class},"companies":get_permitted_companies(),"quick_actions":_desktop_shortcuts(),"open_items":_safe_menu(get_open_menu,6),"attention":{k:v for k,v in attention.items() if k != "all_items"},"module_counters":build_module_counters(attention,experience.get("modules") or []),"role_snapshot":build_role_snapshot(attention,experience.get("modules") or []),"desktop_metrics":desktop_metrics,"desktop_home":desktop_home})
    return experience
