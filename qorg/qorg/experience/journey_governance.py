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

def _reconnect(stages,transitions,strict=False):
    from qorg.qorg.experience.journey_graph import project_transitions
    return project_transitions(stages, transitions, strict=strict)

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
    result["stages"]=stages; result["transitions"]=_reconnect(stages,result.get("transitions",[]),result.get("reconnect_policy")=="Strict"); return result,{"applied":True,"hidden":sorted(hidden)}

def _managed_doc_to_definition(doc):
    """Translate a managed record into the existing generic-journey contract."""
    if doc.get("configuration_status") == "Retired":
        return None
    stages = [{
        "key": row.stage_key, "label": row.label, "doctype": row.document_type,
        "feature": row.feature_key or None,
        "kind": str(row.stage_type or "Custom").lower(),
        "sequence": row.sequence, "parallel_group": row.parallel_group or None,
        "optional": not bool(getattr(row, "required_stage", 1)),
        "completion_policy": getattr(row, "completion_policy", None),
        "condition": getattr(row,"condition",None),
    } for row in doc.stages if row.enabled]
    transitions = [{
        "from_stage": row.from_stage, "to_stage": row.to_stage,
        "transition_type": row.transition_type, "priority": row.priority,
        "branch_key": row.branch_key or None,
        "parallel_group": row.parallel_group or None,
        "join_policy": row.join_policy or None,
        "condition": getattr(row,"condition",None),
    } for row in doc.transitions if row.enabled]
    # A disabled stage is an explicit presentation decision; reconnect via
    # the stored graph only when its configured policy permits it.
    if any(not row.enabled for row in doc.stages):
        transitions = _reconnect(stages,transitions,doc.get("reconnect_policy")=="Strict")
    definition = {
        "label": doc.label, "stages": tuple(stages),
        "transitions": tuple(transitions), "source": "managed",
        "definition_source": doc.get("definition_source"),
        "version": doc.version, "journey_key": doc.journey_key,
        "company": doc.company, "root_doctype": doc.reference_document_type,
        "priority": doc.priority or 100,
        "is_default": bool(doc.is_default),
        "journey_type": doc.journey_type,
        "reconnect_policy": doc.get("reconnect_policy") or "Nearest Available",
        "provider": doc.get("provider"),
        "definition_name": doc.name,
        "applicability_mode": doc.get("applicability_mode") or "All",
        "applicability_rules": tuple({"source_field": row.source_field, "operator": row.operator, "expected_value": row.expected_value} for row in (doc.get("applicability_rules") or [])),
    }
    report = validate_definition({"stages": stages, "transitions": transitions})
    return definition if report["valid"] else None


def get_applicable_managed_definitions(doctype, company=None, *, document=None):
    """Discover enabled managed routes, including customer-created keys.

    Company-specific definitions supersede global definitions with the same
    journey key. Different keys remain distinct advisory routes. Child-stage
    membership permits opening the journey from a downstream document.
    """
    if not frappe.db.exists("DocType", "Document Journey"):
        return []
    rows = frappe.get_all(
        "Document Journey", filters={"enabled": 1},
        fields=["name", "journey_key", "company", "reference_document_type", "priority"],
        limit_page_length=0,
    )
    # With a downstream document lacking a company field, verify the actual
    # root before applying a company-scoped route; never assume the user's
    # default company is the company of the document.
    root_scope_required = document is not None and not company
    rows = [row for row in rows if not row.company or root_scope_required or (company and row.company == company)]
    if not rows:
        return []
    names = [row.name for row in rows]
    children = frappe.get_all(
        "Journey Stage",
        filters={"parenttype": "Document Journey", "parent": ["in", names],
                 "document_type": doctype, "enabled": 1},
        pluck="parent", distinct=True, limit_page_length=0,
    )
    eligible = set(children)
    selected = {}
    for row in rows:
        if row.reference_document_type != doctype and row.name not in eligible:
            continue
        existing = selected.get(row.journey_key)
        # Exact company match wins; stable name order resolves same-scope ties.
        score = (1 if company and row.company == company else 0,
                 -int(row.priority or 100))
        if existing is None or score > existing[0] or (score == existing[0] and row.name < existing[1].name):
            selected[row.journey_key] = (score, row)
    definitions = []
    for key, (_score, row) in selected.items():
        definition = _managed_doc_to_definition(frappe.get_doc("Document Journey", row.name))
        if definition and root_scope_required and row.company:
            from qorg.qorg.experience.journey_verified_links import resolve_builtin_chain
            from qorg.qorg.experience.journey_configuration import resolve_root
            stages = [stage for stage in definition.get("stages",()) if frappe.db.exists("DocType",stage["doctype"])]
            connected = resolve_builtin_chain(document,stages,key,definition=definition)
            root = resolve_root(document,definition,connected)
            if root is None or root.get("company") != row.company:
                continue
        if definition:
            definitions.append((key, definition))
    return sorted(definitions, key=lambda item: (int(item[1].get("priority") or 100), item[1]["label"], item[0]))


def load_managed_definition(key, company=None):
    """Backward-compatible exact-key lookup for existing consumers."""
    if not frappe.db.exists("DocType", "Document Journey"):
        return None
    rows = frappe.get_all(
        "Document Journey", filters={"journey_key": key, "enabled": 1},
        fields=["name", "company", "priority"], limit_page_length=0,
    )
    rows = [row for row in rows if not row.company or (company and row.company == company)]
    rows.sort(key=lambda row: (0 if company and row.company == company else 1,
                               int(row.priority or 100), row.name))
    for row in rows:
        definition = _managed_doc_to_definition(frappe.get_doc("Document Journey", row.name))
        if definition:
            return definition
    return None

@frappe.whitelist()
def audit():
    frappe.only_for("System Manager")
    rows=[]
    if frappe.db.exists("DocType","Document Journey"):
        for name in frappe.get_list("Document Journey",filters={"enabled":1},pluck="name",limit_page_length=0):
            doc=frappe.get_doc("Document Journey",name); rows.append({"name":name,"report":validate_definition({"stages":[x.as_dict() for x in doc.stages],"transitions":[x.as_dict() for x in doc.transitions]})})
    return {"journeys":rows,"ok":all(x["report"]["valid"] for x in rows)}
