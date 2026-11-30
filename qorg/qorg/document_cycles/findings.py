from __future__ import annotations
from collections import defaultdict


def procurement_findings(graph):
    findings = []
    incoming, outgoing = defaultdict(list), defaultdict(list)
    by_id = {node["id"]: node for node in graph["nodes"]}
    for edge in graph["edges"]:
        incoming[edge["target"]].append(edge); outgoing[edge["source"]].append(edge)
    for node in graph["nodes"]:
        nid = node["id"]
        if node.get("overdue"):
            findings.append({"severity": "Warning", "code": "OVERDUE", "node": nid, "message": "Document is overdue and the cycle is still open."})
        if node["normalized_status"] in {"Rejected", "Blocked"}:
            findings.append({"severity": "Critical", "code": "BLOCKED_OR_REJECTED", "node": nid, "message": "Document blocks or rejects the related cycle path."})
        if node["doctype"] == "Purchase Order" and node["normalized_status"] != "Cancelled":
            downstream = [by_id.get(e["target"], {}) for e in outgoing[nid]]
            if node["docstatus"] == 1 and not any(x.get("doctype") in {"Purchase Receipt", "Purchase Invoice"} for x in downstream):
                findings.append({"severity": "Info", "code": "ORDER_WITHOUT_FULFILMENT", "node": nid, "message": "Submitted Purchase Order has no linked receipt or invoice yet."})
        if node["doctype"] == "Purchase Invoice" and node["docstatus"] == 1:
            if not any(by_id.get(e["source"], {}).get("doctype") in {"Purchase Order", "Purchase Receipt"} for e in incoming[nid]):
                findings.append({"severity": "Warning", "code": "STANDALONE_INVOICE", "node": nid, "message": "Purchase Invoice is not linked to a visible order or receipt; verify approved exception route."})
    return findings
