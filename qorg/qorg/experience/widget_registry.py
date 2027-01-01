"""Unified Widget Registry and component state contract."""
from __future__ import annotations
from dataclasses import dataclass,asdict
from datetime import datetime,timezone
import json
import frappe
from frappe.utils import now_datetime
CONTRACT_VERSION="widget-contract-v1"
STATES=("loading","ready","empty","stale","restricted","error")
BUILTINS={
 "overview_quick_actions":{"label":"Quick Actions","type":"Action","provider":"qorg.qorg.design_system.api.get_quick_create_menu","placement":"Overview","interaction":"Route","refresh":"On Load","stale_after":900,"definition":"Permission-filtered create actions.","surfaces":("organization-overview",)},
 "overview_open_items":{"label":"Favorite Resources","type":"List","provider":"qorg.qorg.design_system.api.get_open_menu","placement":"Overview","interaction":"Route","refresh":"On Load","stale_after":900,"definition":"Permission-filtered favorite resources.","surfaces":("organization-overview",)},
 "attention_center":{"label":"Needs Attention","type":"Attention","provider":"qorg.qorg.experience.attention.collect_attention","placement":"Attention Center","interaction":"Route","refresh":"Every 5 Minutes","stale_after":300,"definition":"Permission-filtered operational attention items.","surfaces":("organization-overview","executive-brief","my-work-center")},
 "my_work_assignments":{"label":"My Assigned Work","type":"List","provider":"qorg.qorg.experience.attention_providers.todo_provider","placement":"My Work Center","interaction":"Route","refresh":"Every 5 Minutes","stale_after":300,"definition":"Permission-filtered open ToDo assignments for the signed-in user.","surfaces":("my-work-center",)},
 "module_counters":{"label":"Module Counters","type":"Module Counter","provider":"qorg.qorg.experience.snapshot.build_module_counters","placement":"Overview","interaction":"Route","refresh":"Every 15 Minutes","stale_after":900,"definition":"Permission-filtered counters for visible application modules.","surfaces":("organization-overview",)},
 "executive_metrics":{"label":"Executive Indicators","type":"Metric","provider":"qorg.qorg.experience.executive_brief.build_executive_brief","placement":"Executive Brief","interaction":"Route","refresh":"Manual","stale_after":3600,"definition":"Explainable permission-filtered executive indicators.","surfaces":("executive-brief",)},
 "document_summary":{"label":"Document Summary","type":"Document Summary","provider":"qorg.qorg.experience.document_experience.get_document_experience_payload","placement":"Document Context","interaction":"Inline Expand","refresh":"On Load","stale_after":900,"definition":"Metadata-guarded summary and related records for the current document.","surfaces":("form",)},
 "journey_rail":{"label":"Document Journey","type":"Journey","provider":"qorg.qorg.experience.generic_journeys.get_document_journey_payload","placement":"Journey Rail","interaction":"Inline Expand","refresh":"On Load","stale_after":900,"definition":"Permission-filtered governed document journey evidence.","surfaces":("form",)},
}

def state_envelope(*,state,data=None,last_success_at=None,stale_after=900,restriction_reason=None,error_code=None,retryable=False,message=None):
    if state not in STATES: raise ValueError(f"Unsupported widget state: {state}")
    return {"state":state,"data":data,"last_success_at":last_success_at,"stale_after":int(stale_after or 0),"restriction_reason":restriction_reason,"error_code":error_code,"retryable":bool(retryable),"message":message}

def infer_state(data,*,last_success_at=None,stale_after=900,restricted=False,error_code=None):
    if restricted:return state_envelope(state="restricted",stale_after=stale_after,restriction_reason="Current permissions do not allow this information.")
    if error_code:return state_envelope(state="error",stale_after=stale_after,error_code=error_code,retryable=True)
    if data in (None,[],{},()):return state_envelope(state="empty",data=data,last_success_at=last_success_at,stale_after=stale_after)
    if last_success_at:
        age=(now_datetime()-frappe.utils.get_datetime(last_success_at)).total_seconds()
        if age>int(stale_after or 0):return state_envelope(state="stale",data=data,last_success_at=last_success_at,stale_after=stale_after,retryable=True)
    return state_envelope(state="ready",data=data,last_success_at=last_success_at or now_datetime(),stale_after=stale_after)

def _safe_route(value):
    if not value:
        return None
    try:
        route = json.loads(value)
    except (ValueError, TypeError):
        return None
    return route if isinstance(route, list) and len(route) <= 4 else None


def _safe_int(value, default, minimum, maximum):
    try:
        return max(minimum, min(maximum, int(value)))
    except (TypeError, ValueError, OverflowError):
        return default


def _managed():
    if not frappe.db.exists("DocType","Widget Definition"):return {}
    rows=frappe.get_all("Widget Definition",filters={"enabled":1},fields=["*"],limit_page_length=0)
    result={}
    for r in rows:
        result[r.widget_key]={"label":r.label,"type":r.widget_type,"provider":r.provider_method,"placement":r.placement,"interaction":r.interaction,"refresh":r.refresh_policy,"stale_after":r.stale_after_seconds,"definition":r.definition,"surfaces":tuple(x.strip() for x in (r.surfaces or "").split(",") if x.strip()),"devices":tuple(x.strip() for x in (r.device_classes or "").split(",") if x.strip()),"languages":tuple(x.strip() for x in (r.languages or "").split(",") if x.strip()),"required_feature":r.required_feature,"roles":tuple(x.strip() for x in (r.allowed_roles or "").split(",") if x.strip()),"route":_safe_route(r.route_json),"source":"managed","display_style":r.get("display_style") or "List","item_limit":r.get("item_limit") or 5,"show_empty_state":r.get("show_empty_state",1),"show_item_count":r.get("show_item_count",1),"show_item_actions":r.get("show_item_actions",1)}
    return result

def registry():
    result={k:{**v,"source":"builtin"} for k,v in BUILTINS.items()}
    if frappe.db.exists("DocType", "Widget Definition"):
        # Read the builtin switches together instead of issuing two queries
        # for every key on every page registry resolution.
        for record in frappe.get_all("Widget Definition",
                filters={"widget_key": ["in", list(BUILTINS)]},
                fields=["widget_key", "enabled"], limit_page_length=0):
            if not record.get("enabled"):
                result.pop(record.get("widget_key"), None)
    for key, value in _managed().items():
        if key in BUILTINS and key not in result:
            continue
        if key in result:
            # Never replace a trusted builtin provider with configured code.
            result[key] = {**result[key], "label": value["label"],
                           "enabled": True, "placement": value["placement"],
                           "surfaces": tuple(set(result[key]["surfaces"]).intersection(value["surfaces"])) if value["surfaces"] else result[key]["surfaces"],
                           "roles": value["roles"], "devices": value["devices"], "languages": value["languages"], "required_feature": value["required_feature"],
                           "interaction": value["interaction"],
                           "refresh": value["refresh"],
                           "stale_after": value["stale_after"],"display_style":value.get("display_style","List"),"item_limit":value.get("item_limit",5),"show_empty_state":value.get("show_empty_state",1),"show_item_count":value.get("show_item_count",1),"show_item_actions":value.get("show_item_actions",1)}
        else:
            result[key] = value
    return result

def _profile_widget_rows(profile, user, company=None):
    """Read only authorized profile rows; absent profile means builtin defaults."""
    if not profile or not frappe.db.exists("DocType", "Experience Profile"):
        return None
    # Only an effective profile resolved for this user may be used. Public
    # registry endpoints do not accept a profile argument from the client.
    from qorg.qorg.experience.profile_service import get_effective_experience
    effective = get_effective_experience(company=company, user=user)
    if effective.get("profile") != profile:
        return None
    doc = frappe.get_doc("Experience Profile", profile)
    return list(doc.get("widgets") or [])


def _apply_profile_rows(widgets, profile_rows, surface):
    """Override enabled, hidden, placement and sequence without executing methods."""
    if profile_rows is None:
        return widgets
    overrides = {}
    for row in profile_rows:
        key = row.get("widget")
        if key and key not in overrides:
            overrides[key] = row
    # Widget Profile Row links to Widget Definition.name. Resolve those names
    # to widget_key without granting the browser access to configuration rows.
    names = list(overrides)
    if names and frappe.db.exists("DocType", "Widget Definition"):
        for record in frappe.get_all("Widget Definition", filters={"name": ["in", names]},
                                     fields=["name", "widget_key"], limit_page_length=min(len(names), 200)):
            if record.widget_key and record.widget_key not in overrides:
                overrides[record.widget_key] = overrides[record.name]
    result = []
    for item in widgets:
        override = overrides.get(item["widget_key"])
        if override:
            if not override.get("enabled") or override.get("hidden"):
                continue
            placement = override.get("placement")
            if placement and placement != item["placement"]:
                continue
            item = {**item, "sequence": _safe_int(override.get("sequence"), 9999, 0, 9999),
                    "item_limit": _safe_int(override.get("item_limit"), 10, 1, 50)}
            if override.get("refresh_policy"):
                item["refresh"] = {**item["refresh"], "policy": override.get("refresh_policy")}
        result.append(item)
    return sorted(result, key=lambda x: (x.get("sequence", 9999), x["widget_key"]))


def feature_visible(feature, company=None):
    if not feature:
        return True
    from qorg.qorg.experience.service import resolve_experience_feature
    return bool(resolve_experience_feature(feature, company).get("enabled"))


def definition_visible(doc, *, surface=None, user=None, company=None):
    """Configuration can be read internally; data access remains user-scoped."""
    if not doc.get("enabled"):
        return False
    roles = {r.strip() for r in (doc.get("allowed_roles") or "").split(",") if r.strip()}
    surfaces = {x.strip() for x in (doc.get("surfaces") or "").split(",") if x.strip()}
    return ((not roles or bool(roles.intersection(frappe.get_roles(user or frappe.session.user))))
            and (not surface or not surfaces or surface in surfaces)
            and feature_visible(doc.get("required_feature"), company))


def resolve_widgets(*,surface,user=None,company=None,language=None,device_class=None,profile=None):
    user=user or frappe.session.user;roles=set(frappe.get_roles(user));rows=[]
    for key,item in registry().items():
        surfaces=set(item.get("surfaces") or ())
        if (surfaces or key in BUILTINS) and surface not in surfaces:continue
        if item.get("devices") and device_class and device_class not in item["devices"]:continue
        if item.get("languages") and language and language not in item["languages"]:continue
        if item.get("roles") and not roles.intersection(item["roles"]):continue
        if not feature_visible(item.get("required_feature"), company):continue
        rows.append({"widget_key":key,"type":item["type"],"provider":item["provider"],"placement":item["placement"],"visibility":{"surface":surface,"company":company,"language":language,"device_class":device_class},"interaction":{"type":item["interaction"],"route":item.get("route")},"refresh":{"policy":item["refresh"],"stale_after":item["stale_after"]},"states":list(STATES),"definition":item["definition"],"label":item["label"],"source":item["source"], **{prop:item[prop] for prop in ("item_limit","display_style","show_empty_state","show_item_count","show_item_actions") if prop in item}})
    return _apply_profile_rows(rows, _profile_widget_rows(profile, user, company), surface)

def decorate(widget_key,data,**kwargs):
    item=registry().get(widget_key)
    if not item:return {"widget_key":widget_key,"contract_version":CONTRACT_VERSION,"state":state_envelope(state="error",error_code="unknown_widget",retryable=False)}
    return {"widget_key":widget_key,"contract_version":CONTRACT_VERSION,"definition":item["definition"],"state":infer_state(data,stale_after=item["stale_after"],**kwargs)}

@frappe.whitelist()
def get_registry(surface="organization-overview",company=None,language=None,device_class=None):
    from qorg.qorg.experience.page_access import validate_company
    company = validate_company(company, frappe.session.user)
    widgets = resolve_widgets(surface=surface, user=frappe.session.user,
                              company=company, language=language, device_class=device_class)
    return {"contract_version": CONTRACT_VERSION,
            "widgets": [{key: value for key, value in widget.items() if key != "provider"}
                        for widget in widgets]}
