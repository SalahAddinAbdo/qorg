"""Deterministic, explainable progress states for advisory journeys."""
from __future__ import annotations
from qorg.qorg.experience.journey_graph import build_graph, prerequisites_satisfied

TERMINAL={"completed","cancelled","skipped","not_applicable"}
ACTIVE={"active","partial","returned","blocked","reopened"}
STATE_LABELS={"planned":"Planned","ready":"Ready","active":"In Progress","partial":"Partially Completed","completed":"Completed","returned":"Returned","reopened":"Reopened","blocked":"Blocked","cancelled":"Cancelled","skipped":"Skipped","not_applicable":"Not Applicable"}

def _can_be_ready(stage, previous, states, graph):
    """Conservative readiness: no unrelated or disconnected stage is ready.

    The selected route is advisory, so this never blocks document creation.
    """
    if not previous:
        return True
    incoming = graph.get("incoming", {}).get(stage.get("key"), [])
    if incoming:
        return prerequisites_satisfied(stage.get("key"), states, graph)
    # Disconnected stages after route projection must not become new roots.
    return False


def evaluate_progress(stages,current_doctype=None,transitions=None, *, strict=False, require_prior_evidence_for=()):
    graph=build_graph(stages,transitions or [],strict=strict)
    result=[]; states={}
    for index,raw in enumerate(stages):
        stage=dict(raw); state=stage.get("state") or "available"; evidence=stage.get("evidence") or []; reason=stage.get("state_reason")
        is_current = stage.get("is_current_document", bool(current_doctype) and stage.get("doctype") == current_doctype)
        if not stage.get("available",True): state,reason="not_applicable","The stage document or required feature is not available for this company."
        elif state in ACTIVE or state in TERMINAL:
            reason=reason or {"active":"A linked record exists and is still in progress.","partial":"Linked records or operational quantities show partial completion.","completed":"The configured completion evidence has been satisfied.","returned":"A linked return or return-state record was detected.","reopened":"A previously completed stage has been reopened.","blocked":"A linked record is blocked, rejected, on hold, or failed.","cancelled":"The linked evidence was cancelled.","skipped":"The selected route allows this stage to be skipped.","not_applicable":"This stage does not apply to the selected route."}.get(state)
        elif (stage.get("key") in require_prior_evidence_for and not evidence and not is_current
              and any(prior.get("evidence") and prior["state"] in ACTIVE for prior in result)):
            # A later completed setup stage cannot silently bypass earlier
            # linked, unfinished evidence when advertising close-out readiness.
            state,reason="planned","Complete the earlier linked records before starting close-out."
        elif stage.get("optional") and not evidence and not is_current and _can_be_ready(stage, result, states, graph):
            state,reason="skipped","Optional stage without linked evidence."
        elif evidence: state,reason="active","A linked record exists and is awaiting completion."
        elif is_current: state,reason="active","This is the document currently being viewed."
        elif _can_be_ready(stage, result, states, graph):
            state,reason="ready","Previous required stages have completed."
        else: state,reason="planned","This stage is expected later in its branch or parallel lane."
        stage.update(state=state,state_label=STATE_LABELS[state],state_reason=reason,position=index+1,lane_key=stage.get("parallel_group") or "main",graph_level=graph["levels"].get(stage.get("key"),index))
        result.append(stage); states[stage.get("key")]=state
    # Do not pin an in-flight journey to its root when a downstream stage
    # has already been reached. Blocking/return evidence remains prominent.
    current=(next((x for x in result if x["state"] in {"blocked","returned","reopened"}),None)
             or next((x for x in reversed(result) if x["state"] in {"active","partial"}),None)
             or next((x for x in result if x["state"]=="ready"),None)
             or (result[-1] if result else None))
    required=[x for x in result if not x.get("optional") and x["state"]!="not_applicable"]
    completed=sum(x["state"] in {"completed","skipped"} for x in required); applicable=len(required)
    if required and completed==applicable:
        current=required[-1]
    graph_view={k:v for k,v in graph.items() if k not in {"incoming","outgoing"}}
    return {"stages":result,"current_stage":current.get("key") if current else None,"current_stage_label":current.get("label") if current else None,"current_position":current.get("position") if current else 0,"total_stages":applicable,"completed_stages":completed,"progress_percent":round(completed/applicable*100,1) if applicable else (100 if result else 0),"counts":{s:sum(x["state"]==s for x in result) for s in STATE_LABELS},"graph":graph_view,"guidance_only":True,"blocking":False}
