"""Explainable, non-blocking route resolver for document journeys.

The resolver selects the most useful monitoring projection. It never changes
permissions, workflow state, document status, or the user's ability to create
and open standard Frappe records.
"""
from __future__ import annotations

from copy import deepcopy

import frappe

ROUTE_LABELS = {
    "stock_fulfilment": "Stock Fulfilment",
    "standard_purchase": "Standard Purchase",
    "extended_procurement": "Extended Procurement",
    "asset_purchase": "Asset Purchase",
    "generic": "General Route",
}

STANDARD_PURCHASE = {"request", "solicitation", "submission", "order", "receipt", "invoice", "payment"}
EXTENDED_PURCHASE = {"request", "process", "solicitation", "submission", "opening", "evaluation", "award", "order", "receipt", "acceptance", "invoice", "payment", "closure"}


def _get(doc, fieldname, default=None):
    return doc.get(fieldname, default) if hasattr(doc, "get") else default


def _material_request_has_asset(doc):
    if doc.doctype != "Material Request":
        return False
    item_codes = sorted({row.item_code for row in (doc.get("items") or []) if getattr(row, "item_code", None)})
    if not item_codes:
        return False
    return bool(frappe.get_all("Item", filters={"name": ["in", item_codes], "is_fixed_asset": 1}, pluck="name", limit_page_length=1))


def _procurement_projection(doc, definition):
    request_type = (_get(doc, "material_request_type") or "").strip()
    method = (_get(doc, "custom_procurement_method") or "").strip()
    next_action = (_get(doc, "custom_procurement_next_action") or "").strip()
    procurement_type = (_get(doc, "custom_procurement_type") or "").strip()
    estimated_value = _get(doc, "custom_estimated_procurement_value") or 0

    if request_type in {"Material Issue", "Material Transfer", "Customer Provided"}:
        return {
            "route_key": "stock_fulfilment",
            "reason_code": "material_request_stock_purpose",
            "reason": f"Request Type is {request_type}; the monitoring route focuses on stock fulfilment rather than purchasing.",
            "confidence": "High",
            "included_stage_keys": {"request"},
            "extra_stages": ({"key": "stock_entry", "label": "Stock Entry", "doctype": "Stock Entry", "kind": "standard"},),
        }

    if _material_request_has_asset(doc):
        return {
            "route_key": "asset_purchase",
            "reason_code": "fixed_asset_item_detected",
            "reason": "At least one requested item is configured as a Fixed Asset; acquisition and asset registration are shown as the expected route.",
            "confidence": "High",
            "included_stage_keys": STANDARD_PURCHASE,
            "extra_stages": ({"key": "asset", "label": "Asset Registration", "doctype": "Asset", "kind": "standard", "after_key": "receipt"},),
        }

    expanded = next_action == "Create Procurement Process" or bool(method) or procurement_type in {"Services", "Works", "Mixed"}
    if expanded:
        detail = method or next_action or procurement_type
        return {
            "route_key": "extended_procurement",
            "reason_code": "procurement_policy_requires_extended_route",
            "reason": f"Procurement policy data indicates an extended route ({detail}); optional managed procurement stages are included when enabled.",
            "confidence": "High" if next_action or method else "Medium",
            "included_stage_keys": EXTENDED_PURCHASE,
            "extra_stages": (),
            "facts": {"procurement_method": method, "procurement_type": procurement_type, "estimated_value": estimated_value},
        }

    return {
        "route_key": "standard_purchase",
        "reason_code": "standard_purchase_fallback",
        "reason": "The request is for Purchase and no active policy result requires the extended procurement route; standard ERPNext purchasing stages are shown.",
        "confidence": "Medium",
        "included_stage_keys": STANDARD_PURCHASE,
        "extra_stages": (),
    }


def resolve_route(doc, journey_key, definition):
    """Return an explainable presentation route without enforcing it."""
    if journey_key == "procure_to_pay" and doc.doctype == "Material Request":
        result = _procurement_projection(doc, definition)
    else:
        result = {
            "route_key": "generic",
            "reason_code": "journey_definition_applies",
            "reason": "The configured journey contains this document type. The route is shown for monitoring and guidance.",
            "confidence": "Medium",
            "included_stage_keys": {stage["key"] for stage in definition.get("stages", ())},
            "extra_stages": (),
        }
    result["route_label"] = (definition.get("label") if result["route_key"] == "generic" else ROUTE_LABELS[result["route_key"]])
    result["guidance_only"] = True
    result["blocking"] = False
    return result


def apply_route_projection(definition, resolution):
    result = deepcopy(definition)
    included = set(resolution.get("included_stage_keys") or ())
    base = [stage for stage in result.get("stages", ()) if stage.get("key") in included]
    existing = {stage.get("key") for stage in base}
    for stage in resolution.get("extra_stages") or ():
        if stage.get("key") in existing or not frappe.db.exists("DocType", stage.get("doctype")):
            continue
        item = deepcopy(stage)
        after_key = item.pop("after_key", None)
        insert_at = next((index + 1 for index, row in enumerate(base) if row.get("key") == after_key), len(base))
        base.insert(insert_at, item)
        existing.add(item.get("key"))
    result["stages"] = tuple(base)
    valid = {stage["key"] for stage in base}
    result["transitions"] = tuple(
        row for row in result.get("transitions", ())
        if row.get("from_stage") in valid and row.get("to_stage") in valid
    )
    if not result["transitions"]:
        result["transitions"] = tuple(
            {"from_stage": a["key"], "to_stage": b["key"], "transition_type": "Next", "priority": 100}
            for a, b in zip(base, base[1:])
        )
    # Keep the configured Document Journey name; route projection is metadata.
    result["route_label"] = resolution["route_label"]
    return result
