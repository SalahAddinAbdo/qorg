"""Conservative, permission-safe document relationship verification.

Only direct Link fields or parent-owned child Link fields count as evidence.
Shared project/company membership is never proof of one document chain.
"""
from __future__ import annotations

from collections import defaultdict, deque

import frappe

MAX_DEPTH = 8
MAX_RECORDS = 80
MAX_PER_EDGE = 20
NON_RELATION_FIELDS = {"company", "project", "cost_center", "department", "branch", "owner", "modified_by"}


def _readable(doctype, name=None):
    return bool(frappe.has_permission(doctype, "read", name))


def _neighbors(source_type, source_name, target_type):
    if not frappe.db.exists("DocType", target_type) or not _readable(target_type):
        return []
    result = set()
    source_meta = frappe.get_meta(source_type)
    target_meta = frappe.get_meta(target_type)
    # Explicit Link from the source to the target.
    if _readable(source_type, source_name):
        for df in source_meta.fields:
            if df.fieldtype == "Link" and df.options == target_type and df.fieldname not in NON_RELATION_FIELDS:
                target = frappe.db.get_value(source_type, source_name, df.fieldname)
                if target and frappe.db.exists(target_type, target) and _readable(target_type, target):
                    result.add(target)
    # Explicit Link in a child row owned by the source document.
    for table in source_meta.fields:
        if table.fieldtype != "Table" or not table.options or not frappe.db.exists("DocType", table.options):
            continue
        child_meta = frappe.get_meta(table.options)
        for df in child_meta.fields:
            if df.fieldtype != "Link" or df.options != target_type or df.fieldname in NON_RELATION_FIELDS:
                continue
            rows = frappe.get_all(table.options,
                filters={"parenttype": source_type, "parent": source_name,
                         "parentfield": table.fieldname},
                pluck=df.fieldname, distinct=True, limit_page_length=MAX_PER_EDGE)
            for name in rows:
                if name and frappe.db.exists(target_type, name) and _readable(target_type, name):
                    result.add(name)
    # Explicit Link from the target to the source.
    for df in target_meta.fields:
        if df.fieldtype == "Link" and df.options == source_type:
            for row in frappe.get_list(target_type, filters={df.fieldname: source_name}, pluck="name", limit_page_length=MAX_PER_EDGE):
                if _readable(target_type, row):
                    result.add(row)
    # Child tables belonging to the target parent, with a Link to source.
    for table in target_meta.fields:
        if table.fieldtype != "Table" or not table.options or not frappe.db.exists("DocType", table.options):
            continue
        child_meta = frappe.get_meta(table.options)
        for df in child_meta.fields:
            if df.fieldtype != "Link" or df.options != source_type or df.fieldname in NON_RELATION_FIELDS:
                continue
            # Child rows are queried for candidate parent IDs only. Parent
            # records are checked individually against Frappe read permissions.
            rows = frappe.get_all(table.options,
                filters={"parenttype": target_type, "parentfield": table.fieldname, df.fieldname: source_name},
                pluck="parent", distinct=True, limit_page_length=MAX_PER_EDGE)
            for name in rows:
                if _readable(target_type, name):
                    result.add(name)
    return sorted(result)[:MAX_PER_EDGE]


def resolve_verified_chain(doc, stages):
    """Return only confirmed records connected to the open document.

    Unknown relationships are not treated as completed stages. No write occurs.
    """
    types = {row.get("doctype") for row in stages if row.get("doctype")}
    # Restrict traversal to adjacent stage types. This prevents a generic
    # shared document reference from joining unrelated operational chains.
    ordered = [row.get("doctype") for row in stages if row.get("doctype")]
    adjacent = defaultdict(set)
    for left, right in zip(ordered, ordered[1:]):
        if left != right:
            adjacent[left].add(right)
            adjacent[right].add(left)
    found = defaultdict(set)
    found[doc.doctype].add(doc.name)
    queue = deque([(doc.doctype, doc.name, 0)])
    visited = {(doc.doctype, doc.name)}
    while queue and len(visited) < MAX_RECORDS:
        source_type, source_name, depth = queue.popleft()
        if depth >= MAX_DEPTH:
            continue
        for target_type in sorted(adjacent.get(source_type, set()) & types):
            for name in _neighbors(source_type, source_name, target_type):
                identity = (target_type, name)
                found[target_type].add(name)
                if identity not in visited and len(visited) < MAX_RECORDS:
                    visited.add(identity)
                    queue.append((target_type, name, depth + 1))
    return {doctype: sorted(names) for doctype, names in found.items()}


def verified_stage_evidence(doc, stages):
    from qorg.qorg.experience.journey_evidence import _display_fields, _state
    from qorg.qorg.experience.journey_metrics import get_document_metrics, completion_from_metrics
    connected = resolve_verified_chain(doc, stages)
    result = {}
    stage_occurrences = defaultdict(int)
    for row in stages:
        stage_occurrences[row.get("doctype")] += 1
    for stage in stages:
        target = stage.get("doctype")
        items = []
        # A repeated DocType cannot be attributed to one stage from type-only
        # evidence. Leave it unresolved until a stage-specific rule exists.
        candidates = [] if stage_occurrences[target] > 1 else connected.get(target, [])
        for name in candidates[:MAX_PER_EDGE]:
            if not _readable(target, name):
                continue
            row = frappe.db.get_value(target, name, _display_fields(target), as_dict=True)
            if not row:
                continue
            metrics = get_document_metrics(target, name)
            items.append({"doctype": target, "name": name,
                          "state": completion_from_metrics(target, metrics) or _state(row),
                          "modified": row.get("modified"), "source": "verified_document_link",
                          "metrics": metrics})
        result[stage["key"]] = items
    return result
