"""Explainable, non-blocking route resolver for document journeys."""
from __future__ import annotations

from copy import deepcopy

import frappe

ROUTE_LABELS = {
    "stock_fulfilment": "Stock Fulfilment",
    "standard_purchase": "Standard Purchase",
    "direct_purchase": "Direct Purchase",
    "rfq_purchase": "Request for Quotation",
    "extended_procurement": "Extended Procurement",
    "asset_purchase": "Asset Purchase",
    "generic": "General Route",
}

STANDARD_PURCHASE = {"request", "solicitation", "submission", "order", "receipt", "invoice", "payment"}
DIRECT_PURCHASE = {"request", "order", "receipt", "invoice", "payment"}
MANAGED = {"process", "notice", "bid", "opening", "precheck", "technical", "financial",
           "summary", "recommendation", "award", "contract", "framework", "call_off", "evaluation", "closure"}
EXTENDED_PURCHASE = DIRECT_PURCHASE | MANAGED | {"acceptance"}


def _get(doc, fieldname, default=None):
    return doc.get(fieldname, default) if hasattr(doc, "get") else default


def _material_request_has_asset(doc):
    if doc.doctype != "Material Request":
        return False
    codes = {row.get("item_code") for row in (doc.get("items") or []) if row.get("item_code")}
    # A visible request's item links do not grant access to arbitrary Items.
    return any(frappe.has_permission("Item", "read", code)
               and frappe.db.get_value("Item", code, "is_fixed_asset") for code in codes)


def _procurement_projection(doc, definition):
    purpose = (_get(doc, "material_request_type") or "").strip()
    method = (_get(doc, "custom_procurement_method") or _get(doc, "procurement_method") or "").strip()
    action = "Create Procurement Process" if doc.doctype == "Procurement Process" else (_get(doc, "custom_procurement_next_action") or "").strip()
    procurement_type = (_get(doc, "custom_procurement_type") or _get(doc, "procurement_type") or "").strip()
    if purpose in {"Material Issue", "Material Transfer", "Customer Provided", "Manufacture"}:
        return {"route_key":"stock_fulfilment","reason_code":"material_request_stock_purpose",
                "reason":f"Request Type is {purpose}; stock fulfilment is monitored rather than purchasing.",
                "confidence":"High","included_stage_keys":{"request","stock_entry"},
                "extra_stages":({"key":"stock_entry","label":"Stock Entry","doctype":"Stock Entry","kind":"standard"},)}
    if action == "Create Procurement Process":
        route, stages = "extended_procurement", set(EXTENDED_PURCHASE)
        if method and frappe.db.exists("Procurement Method", method):
            requirements = frappe.get_doc("Procurement Method", method)
            if not requirements.get("requires_technical_evaluation"):
                stages.discard("technical")
            if not requirements.get("requires_financial_evaluation"):
                stages.discard("financial")
            if not requirements.get("requires_opening_committee"):
                stages.discard("opening")
            if requirements.get("procurement_mode") != "Framework":
                stages.difference_update({"framework","call_off"})
            else:
                stages.discard("contract")
    elif action == "Create Purchase Order":
        route, stages = "direct_purchase", set(DIRECT_PURCHASE)
    elif action == "Create RFQ":
        route, stages = "rfq_purchase", set(STANDARD_PURCHASE)
    else:
        route, stages = "standard_purchase", set(STANDARD_PURCHASE)
    if procurement_type in {"Services","Works","Consultancy","Mixed"}:
        stages.add("acceptance")
    # Asset acquisition follows the selected purchase method, not a separate
    # bypass of an approved managed procurement policy.
    extras = ()
    if _material_request_has_asset(doc):
        route = "asset_purchase"
        stages.add("asset")
        extras = ({"key":"asset","label":"Asset Registration","doctype":"Asset","kind":"standard","after_key":"receipt"},)
    return {"route_key":route,"reason_code":"procurement_policy_route" if action else "standard_purchase_fallback",
            "reason":f"Selected purchase route: {action or 'Standard ERPNext purchasing'}{' — ' + method if method else ''}.",
            "confidence":"High" if action else "Medium","included_stage_keys":stages,"extra_stages":extras,
            "facts":{"procurement_method":method,"procurement_type":procurement_type,
                     "estimated_value":_get(doc,"custom_estimated_procurement_value") or 0}}


def resolve_route(doc, journey_key, definition, connected=None):
    """Use the same uniquely verified request policy on all linked forms."""
    result = None
    if journey_key == "procure_to_pay":
        if doc.doctype == "Material Request":
            result = _procurement_projection(doc, definition)
        else:
            roots = (connected or {}).get("Material Request") or []
            if len(roots) == 1 and frappe.has_permission("Material Request", "read", roots[0]):
                result = _procurement_projection(frappe.get_doc("Material Request", roots[0]), definition)
            elif len(roots) > 1:
                result = {"route_key":"generic","reason_code":"multiple_request_roots",
                          "reason":"Multiple linked Material Requests were verified. No single request policy is assumed.",
                          "confidence":"Medium","included_stage_keys":set(EXTENDED_PURCHASE)|STANDARD_PURCHASE|{"asset","stock_entry"},"extra_stages":()}
            elif len((connected or {}).get("Procurement Process", ())) == 1:
                process = (connected or {})["Procurement Process"][0]
                result = _procurement_projection(frappe.get_doc("Procurement Process", process), definition)
            elif doc.doctype == "Procurement Process":
                result = _procurement_projection(doc, definition)
            elif doc.doctype == "Stock Entry":
                result = {"route_key":"stock_fulfilment","reason_code":"standalone_stock_fulfilment",
                          "reason":"No readable purchase request is linked to this stock entry.","confidence":"Low",
                          "included_stage_keys":{"request","stock_entry"},"extra_stages":()}
            else:
                stage_types = {row["doctype"] for row in definition.get("stages",()) if row["key"] in MANAGED}
                keys = set(EXTENDED_PURCHASE if doc.doctype in stage_types else STANDARD_PURCHASE)
                if doc.doctype == "Asset":
                    keys.add("asset")
                result = {"route_key":"generic","reason_code":"unverified_request_root",
                          "reason":"No unique readable request was verified. Only linked records determine progress.",
                          "confidence":"Low","included_stage_keys":keys,"extra_stages":()}
    if result is None:
        result = {"route_key":"generic","reason_code":"journey_definition_applies",
                  "reason":"The configured journey contains this document type.","confidence":"Medium",
                  "included_stage_keys":{stage["key"] for stage in definition.get("stages",())},"extra_stages":()}
    if journey_key == "procure_to_pay" and doc.doctype != "Material Request":
        viewed = {stage["key"] for stage in definition.get("stages", ()) if stage["doctype"] == doc.doctype}
        if viewed and not viewed.intersection(result["included_stage_keys"]):
            result["included_stage_keys"].update(viewed)
            result["reason"] += " The viewed document is outside the selected route and is shown as linked evidence."
            result["route_discrepancy"] = True
    result["route_label"] = definition.get("label") if result["route_key"] == "generic" else ROUTE_LABELS[result["route_key"]]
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
    from qorg.qorg.experience.journey_graph import project_transitions
    result["transitions"] = tuple(project_transitions(base, result.get("transitions") or ()))
    if journey_key == "procure_to_pay" and doc.doctype != "Material Request":
        viewed = {stage["key"] for stage in definition.get("stages", ()) if stage["doctype"] == doc.doctype}
        if viewed and not viewed.intersection(result["included_stage_keys"]):
            result["included_stage_keys"].update(viewed)
            result["reason"] += " The viewed document is outside the selected route and is shown as linked evidence."
            result["route_discrepancy"] = True
    result["route_label"] = resolution["route_label"]
    return result
