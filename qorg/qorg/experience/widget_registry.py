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
 "attention_center":{"label":"Needs Attention","type":"Attention","provider":"qorg.qorg.experience.attention.collect_attention","placement":"Attention Center","interaction":"Route","refresh":"Every 5 Minutes","stale_after":300,"definition":"Permission-filtered operational attention items.","surfaces":("organization-overview","executive-brief")},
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

def _managed():
    if not frappe.db.exists("DocType","Widget Definition"):return {}
    rows=frappe.get_list("Widget Definition",filters={"enabled":1},fields=["*"],limit_page_length=200) if frappe.has_permission("Widget Definition","read") else []
    result={}
    for r in rows:
        result[r.widget_key]={"label":r.label,"type":r.widget_type,"provider":r.provider_method,"placement":r.placement,"interaction":r.interaction,"refresh":r.refresh_policy,"stale_after":r.stale_after_seconds,"definition":r.definition,"surfaces":tuple(x.strip() for x in (r.surfaces or "").split(",") if x.strip()),"devices":tuple(x.strip() for x in (r.device_classes or "").split(",") if x.strip()),"languages":tuple(x.strip() for x in (r.languages or "").split(",") if x.strip()),"required_feature":r.required_feature,"roles":tuple(x.strip() for x in (r.allowed_roles or "").split(",") if x.strip()),"route":json.loads(r.route_json) if r.route_json else None,"source":"managed"}
    return result

def registry():
    result={k:{**v,"source":"builtin"} for k,v in BUILTINS.items()};result.update(_managed());return result

def resolve_widgets(*,surface,user=None,company=None,language=None,device_class=None,profile=None):
    user=user or frappe.session.user;roles=set(frappe.get_roles(user));rows=[]
    for key,item in registry().items():
        surfaces=set(item.get("surfaces") or ())
        if surfaces and surface not in surfaces:continue
        if item.get("devices") and device_class and device_class not in item["devices"]:continue
        if item.get("languages") and language and language not in item["languages"]:continue
        if item.get("roles") and not roles.intersection(item["roles"]):continue
        rows.append({"widget_key":key,"type":item["type"],"provider":item["provider"],"placement":item["placement"],"visibility":{"surface":surface,"company":company,"language":language,"device_class":device_class},"interaction":{"type":item["interaction"],"route":item.get("route")},"refresh":{"policy":item["refresh"],"stale_after":item["stale_after"]},"states":list(STATES),"definition":item["definition"],"label":item["label"],"source":item["source"]})
    return sorted(rows,key=lambda x:(x["placement"],x["widget_key"]))

def decorate(widget_key,data,**kwargs):
    item=registry().get(widget_key)
    if not item:return {"widget_key":widget_key,"contract_version":CONTRACT_VERSION,"state":state_envelope(state="error",error_code="unknown_widget",retryable=False)}
    return {"widget_key":widget_key,"contract_version":CONTRACT_VERSION,"definition":item["definition"],"state":infer_state(data,stale_after=item["stale_after"],**kwargs)}

@frappe.whitelist()
def get_registry(surface="organization-overview",company=None,language=None,device_class=None):
    return {"contract_version":CONTRACT_VERSION,"widgets":resolve_widgets(surface=surface,user=frappe.session.user,company=company,language=language,device_class=device_class)}
