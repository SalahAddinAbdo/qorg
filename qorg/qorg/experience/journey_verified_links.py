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


def _neighbors(source_type, source_name, target_type, *, allow_project=False):
    excluded = NON_RELATION_FIELDS - {"project"} if allow_project and "Project" in (source_type, target_type) else NON_RELATION_FIELDS
    if not frappe.db.exists("DocType", target_type) or not _readable(target_type):
        return []
    result = set()
    source_meta = frappe.get_meta(source_type)
    target_meta = frappe.get_meta(target_type)
    # Child rows are never independently queried as parent records.
    if getattr(source_meta, "istable", False) or getattr(target_meta, "istable", False):
        return []
    # Explicit Link from the source to the target.
    if _readable(source_type, source_name):
        for df in source_meta.fields:
            if df.fieldtype == "Link" and df.options == target_type and df.fieldname not in excluded:
                target = frappe.db.get_value(source_type, source_name, df.fieldname)
                if target and frappe.db.exists(target_type, target) and _readable(target_type, target):
                    result.add(target)
    # Explicit Link in a child row owned by the source document.
    for table in source_meta.fields:
        if table.fieldtype != "Table" or not table.options or not frappe.db.exists("DocType", table.options):
            continue
        child_meta = frappe.get_meta(table.options)
        for df in child_meta.fields:
            if df.fieldname in excluded:
                continue
            filters = {"parenttype": source_type, "parent": source_name, "parentfield": table.fieldname}
            if df.fieldtype == "Dynamic Link" and df.options and child_meta.has_field(df.options):
                filters[df.options] = target_type
            elif df.fieldtype != "Link" or df.options != target_type:
                continue
            rows = frappe.get_all(table.options,
                filters=filters,
                pluck=df.fieldname, distinct=True, limit_page_length=MAX_PER_EDGE)
            for name in rows:
                if name and frappe.db.exists(target_type, name) and _readable(target_type, name):
                    result.add(name)
    # Explicit Link from the target to the source.
    for df in target_meta.fields:
        if df.fieldtype == "Link" and df.options == source_type and df.fieldname not in excluded:
            for row in frappe.get_list(target_type, filters={df.fieldname: source_name}, pluck="name", limit_page_length=MAX_PER_EDGE):
                if _readable(target_type, row):
                    result.add(row)
    # Child tables belonging to the target parent, with a Link to source.
    for table in target_meta.fields:
        if table.fieldtype != "Table" or not table.options or not frappe.db.exists("DocType", table.options):
            continue
        child_meta = frappe.get_meta(table.options)
        for df in child_meta.fields:
            if df.fieldname in excluded:
                continue
            filters = {"parenttype": target_type, "parentfield": table.fieldname, df.fieldname: source_name}
            if df.fieldtype == "Dynamic Link" and df.options and child_meta.has_field(df.options):
                filters[df.options] = source_type
            elif df.fieldtype != "Link" or df.options != source_type:
                continue
            # Child rows are queried for candidate parent IDs only. Parent
            # records are checked individually against Frappe read permissions.
            rows = frappe.get_all(table.options,
                filters=filters,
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


# Explicit shortcuts reflect document-level links used by ERPNext and QOrg.
# No traversal by matching account, supplier, employee, cost center or project.
PROCUREMENT_TYPES = (
    "Material Request", "Procurement Process", "Request for Quotation", "Supplier Quotation",
    "Procurement Notice", "Procurement Submission", "Procurement Bid Opening", "Bid Precheck",
    "Technical Evaluation", "Financial Evaluation", "Evaluation Summary", "Award Recommendation",
    "Award Decision", "Contract", "Framework Agreement", "Framework Call Off", "Purchase Order",
    "Purchase Receipt", "Procure Acceptance", "Purchase Invoice", "Payment Entry", "Stock Entry", "Asset",
)
PROCUREMENT_SHORTCUTS = {
    ("Material Request", target) for target in ("Request for Quotation", "Supplier Quotation",
        "Procurement Process", "Purchase Order", "Purchase Receipt", "Purchase Invoice", "Stock Entry", "Framework Call Off")
} | {
    ("Procurement Process", target) for target in ("Procurement Notice", "Procurement Submission",
        "Procurement Bid Opening", "Bid Precheck", "Technical Evaluation", "Financial Evaluation",
        "Evaluation Summary", "Award Recommendation", "Award Decision", "Contract", "Framework Agreement", "Purchase Order", "Procure Acceptance")
} | {
    ("Request for Quotation", "Supplier Quotation"), ("Supplier Quotation", "Purchase Order"),
    ("Award Decision", "Contract"), ("Award Decision", "Purchase Order"),
    ("Framework Agreement", "Framework Call Off"), ("Framework Call Off", "Purchase Order"),
    ("Contract", "Purchase Order"), ("Purchase Order", "Purchase Receipt"),
    ("Purchase Order", "Purchase Invoice"), ("Purchase Order", "Procure Acceptance"),
    ("Purchase Receipt", "Purchase Invoice"), ("Purchase Receipt", "Procure Acceptance"),
    ("Purchase Receipt", "Asset"), ("Purchase Invoice", "Asset"),
    ("Purchase Invoice", "Payment Entry"), ("Purchase Order", "Payment Entry"),
}
DOMAIN_SHORTCUTS = {
    "procure_to_pay": PROCUREMENT_SHORTCUTS,
    "grant_lifecycle": {("Funding Agreement", "Project"), ("Funding Agreement", "Budget Line"),
                        ("Project", "Budget Line"), ("Project", "Project Compliance Deliverable"),
                        ("Project", "Project Closure"), ("Funding Agreement", "Project Compliance Deliverable")},
    "expense_settlement": {("Employee Advance", "Expense Claim"), ("Employee Advance", "Payment Entry"),
                           ("Expense Claim", "Payment Entry")},
    "order_to_cash": {("Quotation", "Sales Order"), ("Sales Order", "Delivery Note"),
                      ("Sales Order", "Sales Invoice"), ("Delivery Note", "Sales Invoice"),
                      ("Sales Invoice", "Payment Entry"), ("Sales Order", "Payment Entry")},
    "travel_and_settlement": {("Travel Request", "Travel Fund"), ("Travel Request", "Vehicle Trip"),
                             ("Travel Request", "Employee Advance"), ("Travel Request", "Vehicle Request"),
                             ("Vehicle Request", "Vehicle Trip"), ("Travel Request", "Payment Entry"),
                             ("Employee Advance", "Expense Claim"), ("Employee Advance", "Payment Entry"),
                             ("Travel Request", "Travel Report"), ("Travel Request", "Expense Claim"),
                             ("Travel Fund", "Travel Report"), ("Travel Report", "Expense Claim"),
                             ("Expense Claim", "Payment Entry"), ("Travel Fund", "Payment Entry")},
    "training_lifecycle": {("Training Need Request", "Training Event"),
                           ("Training Event", "Training Assessment"), ("Training Event", "Training Result"),
                           ("Training Event", "Training Follow-up"),
                           ("Training Result", "Training Follow-up"), ("Training Follow-up", "Development Action")},
    "participation_lifecycle": {
        ("Participation Application", "Participation Assessment"),
        ("Participation Application", "Participation Engagement"),
        ("Participation Engagement", "Participation Service Log"),
        ("Participation Engagement", "Participation Evaluation"),
        ("Participation Engagement", "Participation Certificate"),
    },
    "fleet_lifecycle": {("Vehicle Request", "Vehicle Trip"), ("Vehicle Trip", "Vehicle Inspection"),
                        ("Vehicle Trip", "Trip Feedback"), ("Vehicle Trip", "Vehicle Log")},
    "stock_handover": {("Material Request", "Stock Handover")},
    "accountability_lifecycle": {("Accountability Case", "Corrective Action"), ("Accountability Case", "Accountability Response Log"), ("Accountability Case", "Accountability Follow-up")},
    "asset_lifecycle": {("Material Request", "Purchase Order"), ("Purchase Order", "Purchase Receipt"),
                        ("Purchase Receipt", "Asset"), ("Asset", "Asset Custody"),
                        ("Asset", "Asset Incident"), ("Asset Custody", "Asset Incident"),
                        ("Asset Incident", "Asset Repair"), ("Asset", "Asset Repair"),
                        ("Asset", "Asset Maintenance"), ("Asset", "Asset Movement"), ("Asset", "Asset Disposal")},
}


def resolve_builtin_chain(doc, stages, journey_key, *, definition=None):
    """Follow directed, typed native links without turning shared peers into evidence.

    Resolve ancestors first. If there is exactly one verified root, follow
    forward from that root so opening a child exposes the same cycle as its
    root. A combined invoice/payment may have multiple roots: never expand
    into unrelated siblings through those ancestors.
    """
    ordered = list(dict.fromkeys(row.get("doctype") for row in stages if row.get("doctype")))
    if doc.doctype not in ordered:
        return {doc.doctype: [doc.name]}
    types = set(ordered)
    if definition:
        by_key = {row["key"]: row["doctype"] for row in stages}
        root_type = definition.get("root_doctype") or ordered[0]
        # Configured connections, not table adjacency, drive evidence lookup.
        pairs = {(by_key[edge["from_stage"]], by_key[edge["to_stage"]])
                 for edge in definition.get("transitions", ())
                 if edge.get("transition_type") in {"Next","Branch","Parallel","Join"}
                 and edge.get("from_stage") in by_key and edge.get("to_stage") in by_key}
        if not pairs and not definition.get("transitions") and definition.get("reconnect_policy") != "Strict":
            pairs = set(zip(ordered, ordered[1:]))
        # A direct root link remains evidence even when an optional intermediate
        # document does not exist. Shared company or employee fields never count.
        pairs |= {(root_type, target) for target in ordered if target != root_type}
    else:
        root_type = ordered[0]
        pairs = set(zip(ordered, ordered[1:])) | DOMAIN_SHORTCUTS.get(journey_key, set())
    forward, backward = defaultdict(set), defaultdict(set)
    for source, target in pairs:
        if source == target or not {source, target} <= types:
            continue
        forward[source].add(target)
        backward[target].add(source)

    def walk(start, adjacency):
        visited = set(start)
        queue = deque((doctype, name, 0) for doctype, name in sorted(start))
        while queue and len(visited) < MAX_RECORDS:
            source_type, source_name, depth = queue.popleft()
            if depth >= MAX_DEPTH:
                continue
            for target_type in sorted(adjacency.get(source_type, ())):
                for name in (_neighbors(source_type, source_name, target_type, allow_project=True)
                             if journey_key == "grant_lifecycle" or (definition and root_type == "Project") else _neighbors(source_type, source_name, target_type)):
                    identity = (target_type, name)
                    if identity in visited:
                        continue
                    if len(visited) >= MAX_RECORDS:
                        break
                    visited.add(identity)
                    queue.append((target_type, name, depth + 1))
        return visited

    current = (doc.doctype, doc.name)
    ancestors = walk({current}, backward)
    roots = {identity for identity in ancestors if identity[0] == root_type}
    if not roots and ancestors:
        earliest = min(ordered.index(identity[0]) for identity in ancestors)
        roots = {identity for identity in ancestors if identity[0] == ordered[earliest]}
    seeds = roots if len(roots) == 1 else {current}
    found = ancestors | walk(seeds, forward) | {current}
    grouped = defaultdict(set)
    for doctype, name in found:
        grouped[doctype].add(name)
    return {doctype: sorted(names) for doctype, names in grouped.items()}


def verified_stage_evidence(doc, stages, connected=None):
    from qorg.qorg.experience.journey_evidence import _display_fields, make_evidence
    if connected is None:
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
            items.append(make_evidence(target, row, "verified_document_link"))
        result[stage["key"]] = items
    return result
