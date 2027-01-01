"""Restricted root conditions and explicitly registered special evidence providers.

No arbitrary Python evaluation or dynamic method import from a settings record.
Unknown values leave an advisory stage visible, rather than asserting a match.
"""
from __future__ import annotations

import ast
import operator

import frappe

from qorg.qorg.experience.journey_applicability import _meta_field

PROVIDER_METHOD = "qorg.qorg.experience.journey_configuration.resolve_special_evidence"
# The existing domain adapter is also supported by an explicit dispatch.
LEGACY_PROVIDER_METHOD = "qorg.qorg.experience.journey_domain_adapters.resolve_domain_evidence"
SUPPORTED_PROVIDER_METHODS = {PROVIDER_METHOD, LEGACY_PROVIDER_METHOD}
COMPARE = {ast.Eq:operator.eq, ast.NotEq:operator.ne, ast.Lt:operator.lt, ast.LtE:operator.le,
           ast.Gt:operator.gt, ast.GtE:operator.ge, ast.In:lambda a,b:a in b,
           ast.NotIn:lambda a,b:a not in b, ast.Is:operator.is_, ast.IsNot:operator.is_not}
UNKNOWN = object()
TRAVEL_VIRTUAL_FIELDS = {"journey_no_cost","journey_advance_expected","journey_vehicle_expected"}


def _travel_value(doc,name):
    costs = doc.get("costings") or []
    funding = doc.get("qorg_funding") or []
    no_cost = bool(costs) and all(row.get("qorg_method") == "No Cost" for row in costs) and not funding
    if name == "journey_no_cost":
        return no_cost
    if name == "journey_advance_expected":
        if no_cost: return False
        if not funding: return UNKNOWN
        return any(row.get("settlement_method") == "Employee Advance" and row.get("payment_responsibility") == "Employee" for row in funding)
    if name == "journey_vehicle_expected":
        if doc.get("qorg_vehicle_request"): return True
        value = doc.get("qorg_vehicle_required")
        return UNKNOWN if value is None else value not in (0,"0",False)
    return UNKNOWN


def _field(node):
    if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == "doc":
        return node.attr
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "get" and isinstance(node.func.value, ast.Name) and node.func.value.id == "doc" and len(node.args) == 1 and not node.keywords and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str):
        return node.args[0].value
    return None


def _parse(expression, root_doctype):
    if not expression or not str(expression).strip():
        return None
    if len(str(expression)) > 500:
        raise ValueError("Journey condition is too long.")
    try:
        tree = ast.parse(str(expression).strip(), mode="eval").body
    except SyntaxError as exc:
        raise ValueError("Enter a simple condition using doc.field and comparisons.") from exc
    if sum(1 for _ in ast.walk(tree)) > 80:
        raise ValueError("Journey condition is too complex.")
    def check(node):
        name = _field(node)
        if name:
            virtual = root_doctype == "Travel Request" and name in TRAVEL_VIRTUAL_FIELDS
            df = _meta_field(root_doctype, name) if name != "docstatus" and not virtual else None
            if name.startswith("_") or (not virtual and name != "docstatus" and (not df or int(getattr(df,"permlevel",0) or 0))):
                raise ValueError("Condition fields must be readable scalar fields of the starting document.")
        elif isinstance(node, ast.Constant) and isinstance(node.value,(str,int,float,bool,type(None))):
            return
        elif isinstance(node,(ast.List,ast.Tuple)):
            for value in node.elts: check(value)
        elif isinstance(node,ast.BoolOp) and isinstance(node.op,(ast.And,ast.Or)):
            for value in node.values: check(value)
        elif isinstance(node,ast.UnaryOp) and isinstance(node.op,ast.Not):
            check(node.operand)
        elif isinstance(node,ast.Compare) and all(type(op) in COMPARE for op in node.ops):
            check(node.left)
            for value in node.comparators: check(value)
        else:
            raise ValueError("Unsupported condition. Use doc.field, constants, comparisons, and/or/not.")
    check(tree)
    return tree


def validate_condition(expression, root_doctype):
    _parse(expression, root_doctype)


def _logical(values, all_values):
    if all_values:
        return False if False in values else UNKNOWN if UNKNOWN in values else True
    return True if True in values else UNKNOWN if UNKNOWN in values else False


def _truth(value):
    return UNKNOWN if value is UNKNOWN else bool(value)


def evaluate_condition(expression, root_doc):
    if not expression or not str(expression).strip():
        return True
    if root_doc is None:
        return None
    try:
        tree = _parse(expression, root_doc.doctype)
        def run(node):
            name = _field(node)
            if name:
                if root_doc.doctype == "Travel Request" and name in TRAVEL_VIRTUAL_FIELDS:
                    return _travel_value(root_doc,name)
                return root_doc.get(name)
            if isinstance(node,ast.Constant): return node.value
            if isinstance(node,(ast.List,ast.Tuple)):
                values = [run(value) for value in node.elts]
                return UNKNOWN if UNKNOWN in values else values
            if isinstance(node,ast.BoolOp):
                return _logical([_truth(run(value)) for value in node.values], isinstance(node.op,ast.And))
            if isinstance(node,ast.UnaryOp):
                value = _truth(run(node.operand))
                return UNKNOWN if value is UNKNOWN else not value
            if isinstance(node,ast.Compare):
                left = run(node.left); outcomes = []
                for op, right_node in zip(node.ops,node.comparators):
                    right = run(right_node)
                    outcomes.append(UNKNOWN if left is UNKNOWN or right is UNKNOWN else COMPARE[type(op)](left,right))
                    left = right
                return _logical(outcomes,True)
            return UNKNOWN
        value = _truth(run(tree))
        return None if value is UNKNOWN else value
    except (ValueError, TypeError, ArithmeticError):
        return None


def resolve_root(doc, definition, connected):
    root = definition.get("root_doctype") or (definition.get("stages") or [{}])[0].get("doctype")
    if doc.doctype == root:
        return doc
    names = (connected or {}).get(root) or []
    if len(names) == 1 and frappe.has_permission(root,"read",names[0]):
        return frappe.get_doc(root,names[0])
    return None


def apply_conditions(definition, root_doc, connected, viewed_type):
    from copy import deepcopy
    from qorg.qorg.experience.journey_graph import project_transitions
    result = deepcopy(definition)
    if not any(row.get("condition") for row in (*result.get("stages",()),*result.get("transitions",()))):
        return result
    result["configured_conditions"] = True
    stages = []
    for stage in result.get("stages",()):
        condition = evaluate_condition(stage.get("condition"),root_doc)
        if condition is False and stage["doctype"] != viewed_type and not (connected or {}).get(stage["doctype"]):
            continue
        if stage.get("condition"):
            stage["condition_status"] = "matched" if condition is True else "not_matched" if condition is False else "unknown"
        stages.append(stage)
    original = result.get("transitions") or []
    edges = []
    for edge in original:
        outcome = evaluate_condition(edge.get("condition"),root_doc)
        if outcome is not False:
            edges.append({**edge,"condition_status":"unknown" if outcome is None else "matched"} if edge.get("condition") else edge)
    # Never manufacture a linear route after an explicit condition removed all edges.
    strict = result.get("reconnect_policy") == "Strict" or bool(original and not edges)
    result["stages"] = stages
    result["transitions"] = project_transitions(stages,edges,strict=strict)
    if original and not result["transitions"]:
        result["reconnect_policy"] = "Strict"
    return result


def resolve_special_evidence(doc, definition, stages, connected):
    """Resolve only shipped parent-child adapters, from readable parent records."""
    from qorg.qorg.experience.journey_domain_adapters import PARENT_CHILD_ADAPTERS, _fleet_child_evidence
    result = {}
    for stage in stages:
        for adapters in PARENT_CHILD_ADAPTERS.values():
            for entries in adapters.values():
                for parent,child,field in entries:
                    if stage["doctype"] != child:
                        continue
                    for name in (connected or {}).get(parent,()):
                        if frappe.has_permission(parent,"read",name):
                            parent_doc = frappe.get_doc(parent,name)
                            result.setdefault(stage["key"],[]).extend(_fleet_child_evidence(parent_doc,child,field))
    return result


def get_provider_evidence(doc, definition, stages, connected):
    name = definition.get("provider")
    if not name:
        return {}, "not_configured"
    if not frappe.db.exists("Journey Provider",name):
        return {}, "unavailable"
    provider = frappe.get_doc("Journey Provider",name)
    if not provider.get("enabled") or provider.get("method") not in SUPPORTED_PROVIDER_METHODS:
        return {}, "unavailable"
    return resolve_special_evidence(doc,definition,stages,connected), "available"
