"""Experience projection over the existing QOrg document-cycle engine.

The document-cycle engine remains the authoritative graph builder. This module
only decides which cycle/stages are visible for the effective company features
and provides a standard-only fallback without modifying ERPNext documents.
"""
from __future__ import annotations

from copy import deepcopy

import frappe

from qorg.qorg.document_cycles.api import get_project_document_cycles
from qorg.qorg.document_cycles.registry import CYCLE_REGISTRY, PROCUREMENT_STAGES
from qorg.qorg.experience.service import resolve_experience_feature

STANDARD_PROCUREMENT_STAGES = (
    "request", "solicitation", "submission", "order_contract",
    "receipt_acceptance", "invoice", "payment",
)

JOURNEY_REGISTRY = {
    "Procurement": {
        "feature_key": "extended_procurement",
        "standard_stages": STANDARD_PROCUREMENT_STAGES,
        "extended_stages": tuple(stage for stage in PROCUREMENT_STAGES if stage not in STANDARD_PROCUREMENT_STAGES),
        "fallback": "Standard Only",
    },
    "Budget Control": {
        "feature_key": "budget_control",
        "standard_stages": (),
        "extended_stages": tuple(CYCLE_REGISTRY["Budget Control"]["stages"]),
        "fallback": "Hide",
    },
    "Contracts": {
        "feature_key": "extended_procurement",
        "standard_stages": (),
        "extended_stages": tuple(CYCLE_REGISTRY["Contracts"]["stages"]),
        "fallback": "Hide",
    },
}

if "Shared Cost Allocation" in CYCLE_REGISTRY:
    JOURNEY_REGISTRY["Shared Cost Allocation"] = {
        "feature_key": "shared_cost_allocation",
        "standard_stages": (),
        "extended_stages": tuple(CYCLE_REGISTRY["Shared Cost Allocation"]["stages"]),
        "fallback": "Hide",
    }


def _project_company(project: str) -> str | None:
    if not project or not frappe.db.exists("Project", project):
        frappe.throw("Project does not exist.", frappe.DoesNotExistError)
    if not frappe.has_permission("Project", "read", project):
        frappe.throw("Not permitted to read this Project.", frappe.PermissionError)
    meta = frappe.get_meta("Project")
    if not meta.has_field("company"):
        return None
    return frappe.db.get_value("Project", project, "company")


def resolve_journey_definition(cycle: str, company: str | None = None) -> dict:
    definition = JOURNEY_REGISTRY.get(cycle)
    if not definition:
        return {"cycle": cycle, "available": False, "mode": "Unsupported", "stages": [], "diagnostics": ["Unknown journey."]}
    feature = resolve_experience_feature(definition["feature_key"], company)
    if feature.get("enabled"):
        stages = (*definition["standard_stages"], *definition["extended_stages"])
        canonical = PROCUREMENT_STAGES if cycle == "Procurement" else CYCLE_REGISTRY[cycle]["stages"]
        stages = [stage for stage in canonical if stage in stages]
        mode = "Extended"
    else:
        stages = list(definition["standard_stages"])
        mode = "Standard Only" if stages else "Hidden"
    return {
        "cycle": cycle,
        "available": bool(stages),
        "mode": mode,
        "feature_key": definition["feature_key"],
        "feature_enabled": bool(feature.get("enabled")),
        "fallback": definition["fallback"],
        "stages": stages,
        "diagnostics": list(feature.get("diagnostics") or []),
    }


def available_project_journeys(project: str) -> list[dict]:
    company = _project_company(project)
    return [resolved for cycle in JOURNEY_REGISTRY if (resolved := resolve_journey_definition(cycle, company))["available"]]



def _stage_state(counts: dict) -> str:
    if counts["blocked"]:
        return "blocked"
    if counts["overdue"]:
        return "overdue"
    if counts["active"]:
        return "active"
    if counts["completed"]:
        return "completed"
    return "empty"


def _stage_summary(stages: list[str], nodes: list[dict], standard_stages: tuple[str, ...]) -> list[dict]:
    summary = []
    standard = set(standard_stages)
    for stage in stages:
        stage_nodes = [node for node in nodes if node.get("stage") == stage]
        counts = {"total": len(stage_nodes), "active": 0, "completed": 0, "blocked": 0, "overdue": 0}
        for node in stage_nodes:
            state = node.get("normalized_status")
            if state == "Completed":
                counts["completed"] += 1
            elif state in {"Blocked", "Rejected"}:
                counts["blocked"] += 1
            elif state != "Cancelled":
                counts["active"] += 1
            if node.get("overdue"):
                counts["overdue"] += 1
        summary.append({"key": stage, "kind": "standard" if stage in standard else "extended", "state": _stage_state(counts), **counts})
    return summary

def _summary(nodes: list[dict], findings: list[dict]) -> dict:
    counts = {"total": len(nodes), "active": 0, "completed": 0, "blocked": 0, "overdue": 0, "exceptions": 0}
    for node in nodes:
        state = node.get("normalized_status")
        if state == "Completed": counts["completed"] += 1
        elif state in {"Blocked", "Rejected"}: counts["blocked"] += 1
        elif state != "Cancelled": counts["active"] += 1
        if node.get("overdue"): counts["overdue"] += 1
    counts["exceptions"] = len(findings or [])
    return counts


def _project_graph(graph: dict, stages: list[str]) -> dict:
    projected = deepcopy(graph)
    allowed = set(stages)
    projected["stages"] = [stage for stage in graph.get("stages") or [] if stage in allowed]
    projected["nodes"] = [node for node in graph.get("nodes") or [] if node.get("stage") in allowed]
    visible = {node.get("id") for node in projected["nodes"]}
    all_edges = graph.get("edges") or []
    adjacency = {}
    for edge in all_edges:
        adjacency.setdefault(edge.get("source"), set()).add(edge.get("target"))
    projected_edges = {(edge.get("source"), edge.get("target")) for edge in all_edges if edge.get("source") in visible and edge.get("target") in visible}
    for source in visible:
        queue, seen = list(adjacency.get(source, ())), set()
        while queue:
            target = queue.pop(0)
            if target in seen:
                continue
            seen.add(target)
            if target in visible:
                if source != target:
                    projected_edges.add((source, target))
                continue
            queue.extend(adjacency.get(target, ()))
    projected["edges"] = [{"source": source, "target": target} for source, target in sorted(projected_edges)]
    projected["findings"] = [finding for finding in graph.get("findings") or [] if not finding.get("node_id") or finding.get("node_id") in visible]
    projected["summary"] = _summary(projected["nodes"], projected["findings"])
    return projected


def get_project_journey(project: str, cycle: str = "Procurement") -> dict:
    company = _project_company(project)
    definition = resolve_journey_definition(cycle, company)
    if not definition["available"]:
        return {"cycle": cycle, "project": project, "company": company, "mode": definition["mode"], "stages": [], "nodes": [], "edges": [], "summary": {}, "diagnostics": definition["diagnostics"]}
    graph = get_project_document_cycles(project, cycle)
    graph = _project_graph(graph, definition["stages"])
    registry_definition = JOURNEY_REGISTRY[cycle]
    graph["stage_summary"] = _stage_summary(graph.get("stages") or [], graph.get("nodes") or [], registry_definition["standard_stages"])
    graph.update({"company": company, "mode": definition["mode"], "feature_key": definition["feature_key"], "diagnostics": definition["diagnostics"]})
    return graph
