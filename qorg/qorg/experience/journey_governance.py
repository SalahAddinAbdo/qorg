"""Governed journey definitions, graph validation and safe customer overrides."""
from __future__ import annotations
from collections import defaultdict, deque
from copy import deepcopy
import re
import frappe
KEY=re.compile(r"^[a-z][a-z0-9_]{1,63}$")
ALLOWED_TYPES={"Next","Branch","Parallel","Join","Return","Reopen"}

def _value(row,key,default=None):
    return row.get(key,default) if isinstance(row,dict) else getattr(row,key,default)

def validate_definition(definition):
    stages=[s for s in definition.get("stages",[]) if int(_value(s,"enabled",1) or 0)]
    transitions=[t for t in definition.get("transitions",[]) if int(_value(t,"enabled",1) or 0)]
    issues=[]; keys=[]
    for stage in stages:
        key=_value(stage,"stage_key") or _value(stage,"key")
        if not key or not KEY.fullmatch(key): issues.append({"code":"invalid_stage_key","message":f"Invalid stage key: {key or '(blank)'}"})
        keys.append(key)
    duplicates=sorted({k for k in keys if k and keys.count(k)>1})
    for key in duplicates: issues.append({"code":"duplicate_stage","message":f"Duplicate stage key: {key}"})
    known=set(keys); graph=defaultdict(set); reverse=defaultdict(set)
    for row in transitions:
        source=_value(row,"from_stage"); target=_value(row,"to_stage"); kind=_value(row,"transition_type","Next")
        if source not in known or target not in known: issues.append({"code":"unknown_transition_stage","message":f"Transition {source} -> {target} references an unknown stage."}); continue
        if source==target: issues.append({"code":"self_loop","message":f"Stage {source} cannot transition to itself."})
        if kind not in ALLOWED_TYPES: issues.append({"code":"invalid_transition_type","message":f"Unsupported transition type: {kind}"})
        if kind not in {"Return","Reopen"}: graph[source].add(target); reverse[target].add(source)
    if known:
        starts=[k for k in keys if k and not reverse[k]]
        if not starts: issues.append({"code":"no_start","message":"The journey has no valid start stage."})
        reachable=set(); queue=deque(starts)
        while queue:
            node=queue.popleft()
            if node in reachable: continue
            reachable.add(node); queue.extend(graph[node]-reachable)
        for key in sorted(known-reachable): issues.append({"code":"unreachable","message":f"Stage {key} is unreachable."})
        color={}
        def visit(node):
            color[node]=1
            for nxt in graph[node]:
                if color.get(nxt)==1: return True
                if color.get(nxt,0)==0 and visit(nxt): return True
            color[node]=2; return False
        if any(color.get(k,0)==0 and visit(k) for k in known): issues.append({"code":"cycle","message":"The forward transition graph contains a cycle. Use Return or Reopen for controlled backward movement."})
    return {"valid":not issues,"issues":issues,"stage_count":len(known),"transition_count":len(transitions)}

def _reconnect(stages,transitions):
    enabled={s["key"] for s in stages}; result=[]
    for row in transitions:
        if row.get("from_stage") in enabled and row.get("to_stage") in enabled: result.append(row)
    if not result and len(stages)>1:
        result=[{"from_stage":a["key"],"to_stage":b["key"],"transition_type":"Next","priority":10} for a,b in zip(stages,stages[1:])]
    return result

def apply_override(definition, override):
    result=deepcopy(definition); stages=[deepcopy(x) for x in result.get("stages",[])]
    def keys(value):
        return [item.strip() for line in str(value or "").splitlines() for item in line.split(",") if item.strip()]
    hidden=set(keys(override.get("hidden_stage_keys")))
    order=keys(override.get("stage_order"))
    known={x["key"] for x in stages}
    if hidden-known or len(order)!=len(set(order)) or set(order)-known: return result,{"applied":False,"reason":"invalid_override"}
    stages=[x for x in stages if x["key"] not in hidden]
    rank={key:i for i,key in enumerate(order)}; stages.sort(key=lambda x:(rank.get(x["key"],len(rank)+int(x.get("sequence") or 0)),int(x.get("sequence") or 0)))
    result["stages"]=stages; result["transitions"]=_reconnect(stages,result.get("transitions",[])); return result,{"applied":True,"hidden":sorted(hidden)}

def load_managed_definition(key,company=None):
    if not frappe.db.exists("DocType","Document Journey"): return None
    filters={"journey_key":key,"enabled":1}; rows=frappe.get_list("Document Journey",filters=filters,fields=["name","company","modified"],order_by="modified desc",limit_page_length=20)
    rows=[r for r in rows if not r.company or r.company==company]
    if not rows:return None
    name=next((r.name for r in rows if company and r.company==company),rows[0].name)
    doc=frappe.get_doc("Document Journey",name)
    stages=[{"key":r.stage_key,"label":r.label,"doctype":r.document_type,"feature":r.feature_key or None,"kind":str(r.stage_type or "Custom").lower(),"sequence":r.sequence,"parallel_group":r.parallel_group or None,"optional":not bool(getattr(r,"required_stage",1)),"completion_policy":getattr(r,"completion_policy",None)} for r in doc.stages if r.enabled]
    transitions=[{"from_stage":r.from_stage,"to_stage":r.to_stage,"transition_type":r.transition_type,"priority":r.priority,"branch_key":r.branch_key or None,"parallel_group":r.parallel_group or None,"join_policy":r.join_policy or None} for r in doc.transitions if r.enabled]
    definition={"label":doc.label,"stages":tuple(stages),"transitions":tuple(transitions),"source":"managed","version":doc.version}
    report=validate_definition({"stages":stages,"transitions":transitions})
    return definition if report["valid"] else None

@frappe.whitelist()
def audit():
    frappe.only_for("System Manager")
    rows=[]
    if frappe.db.exists("DocType","Document Journey"):
        for name in frappe.get_list("Document Journey",filters={"enabled":1},pluck="name",limit_page_length=0):
            doc=frappe.get_doc("Document Journey",name); rows.append({"name":name,"report":validate_definition({"stages":[x.as_dict() for x in doc.stages],"transitions":[x.as_dict() for x in doc.transitions]})})
    return {"journeys":rows,"ok":all(x["report"]["valid"] for x in rows)}
