"""Runtime diagnostics for journey definitions, graphs, evidence and idempotency."""
from __future__ import annotations

import frappe

from qorg.qorg.experience.journey_governance import validate_definition
from qorg.qorg.experience.journey_graph import build_graph


def _table_exists(doctype):
    return frappe.db.exists("DocType", doctype)


def run_diagnostics():
    report = {"ok": True, "models": {}, "definitions": [], "instances": {}, "issues": []}
    for doctype in ("Document Journey", "Journey Stage", "Journey Transition", "Document Journey Instance", "Document Journey Evidence"):
        report["models"][doctype] = bool(_table_exists(doctype))
        if not report["models"][doctype]: report["issues"].append(f"Missing DocType: {doctype}")
    if not report["models"]["Document Journey"]:
        report["ok"] = False; return report
    for name in frappe.get_all("Document Journey", filters={"enabled": 1}, pluck="name", limit_page_length=0):
        doc = frappe.get_doc("Document Journey", name)
        stages = [{"key": row.stage_key, "label": row.label, "doctype": row.document_type, "sequence": row.sequence, "parallel_group": row.parallel_group} for row in doc.stages if row.enabled]
        transitions = [{"from_stage": row.from_stage, "to_stage": row.to_stage, "transition_type": row.transition_type, "branch_key": row.branch_key, "parallel_group": row.parallel_group, "join_policy": row.join_policy} for row in doc.transitions if row.enabled]
        validation = validate_definition({"stages": stages, "transitions": transitions})
        graph = build_graph(stages, transitions)
        item = {"name": name, "journey_key": doc.journey_key, "source": doc.definition_source, "version": doc.version, "validation": validation, "stage_count": len(stages), "transition_count": len(transitions), "lane_count": len(graph["lanes"]), "branched": graph["is_branched"]}
        report["definitions"].append(item)
        if not validation["valid"]: report["issues"].append({"journey": name, "errors": validation["issues"]})
    if report["models"].get("Document Journey Instance"):
        instance_count = frappe.db.count("Document Journey Instance")
        parents_with_evidence = len(frappe.get_all("Document Journey Evidence", fields=["parent"], distinct=True, limit_page_length=0)) if report["models"].get("Document Journey Evidence") else 0
        report["instances"] = {"count": instance_count, "without_evidence": max(0, instance_count - parents_with_evidence)}
    report["ok"] = not report["issues"]
    return report


@frappe.whitelist()
def audit_runtime():
    frappe.only_for("System Manager")
    return run_diagnostics()
