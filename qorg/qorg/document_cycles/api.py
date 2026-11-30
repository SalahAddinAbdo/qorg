from __future__ import annotations
import frappe
from frappe import _
from .engine import build_procurement_graph, build_registered_cycle
from .findings import procurement_findings
from .registry import CYCLE_REGISTRY, available_cycle_names


def _require_project(project):
    if not project or not frappe.db.exists("Project", project):
        frappe.throw(_("Project {0} does not exist.").format(project or ""), frappe.DoesNotExistError)
    if not frappe.has_permission("Project", "read", project):
        frappe.throw(_("You are not permitted to read Project {0}.").format(project), frappe.PermissionError)


@frappe.whitelist()
def get_available_project_cycles(project):
    _require_project(project)
    return [cycle for cycle in available_cycle_names()]


@frappe.whitelist()
def get_project_document_cycles(project, cycle="Procurement"):
    _require_project(project)
    if cycle == "Procurement":
        graph = build_procurement_graph(project)
        graph["findings"] = procurement_findings(graph)
    elif cycle in CYCLE_REGISTRY:
        graph = build_registered_cycle(project, cycle, CYCLE_REGISTRY[cycle])
        graph["findings"] = []
    else:
        frappe.throw(_("Unsupported document cycle: {0}").format(cycle))
    graph["summary"] = _summary(graph)
    return graph


def _summary(graph):
    counts = {"total": len(graph["nodes"]), "active": 0, "completed": 0, "blocked": 0, "overdue": 0, "exceptions": 0}
    for node in graph["nodes"]:
        state = node["normalized_status"]
        if state == "Completed": counts["completed"] += 1
        elif state in {"Blocked", "Rejected"}: counts["blocked"] += 1
        elif state != "Cancelled": counts["active"] += 1
        if node.get("overdue"): counts["overdue"] += 1
    counts["exceptions"] = sum(1 for finding in graph.get("findings", []) if finding["code"] == "STANDALONE_INVOICE")
    return counts
