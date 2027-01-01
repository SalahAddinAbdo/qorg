"""Persist advisory journey snapshots and permission-safe evidence."""
from __future__ import annotations

import json
from copy import deepcopy

import frappe
from frappe.utils import now_datetime

INSTANCE = "Document Journey Instance"


def _instance_name(journey, doctype, name):
    import hashlib
    raw = f"{journey}|{doctype}|{name}"
    return f"DJI-{hashlib.sha256(raw.encode()).hexdigest()[:32]}"


def _journey_name(journey_key):
    return frappe.db.get_value("Document Journey", {"journey_key": journey_key, "enabled": 1}, "name") or journey_key


def _current_stage(stages):
    active = next((row for row in stages if row.get("state") in {"active", "partial", "returned", "blocked", "reopened"}), None)
    if active:
        return active
    return next((row for row in stages if row.get("state") == "ready"), None) or (stages[-1] if stages else None)


def _evidence_rows(stages):
    captured = now_datetime()
    result = []
    for stage in stages:
        for index, item in enumerate(stage.get("evidence") or []):
            doctype, name = item.get("doctype"), item.get("name")
            if not doctype or not name or not frappe.has_permission(doctype, "read", name):
                continue
            result.append({
                "stage_key": stage.get("key"),
                "stage_label": stage.get("label"),
                "document_type": doctype,
                "document_name": name,
                "state": item.get("state") or stage.get("state"),
                "is_primary": 1 if index == 0 else 0,
                "relationship_source": item.get("source") or "resolved_link",
                "modified_on": item.get("modified"),
                "captured_on": captured,
                "state_reason": item.get("reason") or "Saved from permission-visible journey evidence.",
            })
    return result


def persist_journey_instance(root_doc, journey_payload, definition_snapshot=None):
    """Upsert one advisory instance. Failures must never block the source document."""
    if not frappe.db.exists("DocType", INSTANCE):
        return None
    try:
        journey_name = journey_payload.get("definition_name") or _journey_name(journey_payload["key"])
        name = _instance_name(journey_name, root_doc.doctype, root_doc.name)
        exists = frappe.db.exists(INSTANCE, name)
        instance = frappe.get_doc(INSTANCE, name) if exists else frappe.new_doc(INSTANCE)
        route = journey_payload.get("route") or {}
        stages = journey_payload.get("stages") or []
        current = next((row for row in stages if row.get("key") == journey_payload.get("current_stage")), None) or _current_stage(stages) or {}
        instance.update({
            "instance_key": name,
            "journey": journey_name,
            "journey_version": journey_payload.get("definition_version") or 1,
            "route_key": route.get("route_key") or journey_payload["key"],
            "route_label": route.get("route_label") or journey_payload.get("label"),
            "company": root_doc.get("company"),
            "root_document_type": root_doc.doctype,
            "root_document": root_doc.name,
            "current_stage": journey_payload.get("current_stage_label") or current.get("label"),
            "current_state": current.get("state") or "ready",
            "guidance_only": 1,
            "started_on": instance.started_on or root_doc.get("creation") or now_datetime(),
            "last_evaluated_on": now_datetime(),
            "completed_on": (instance.completed_on or now_datetime()) if stages and all(row.get("optional") or row.get("state") in {"completed","skipped","not_applicable"} for row in stages) else None,
            "resolution_source": "Fallback" if route.get("reason_code", "").endswith("fallback") else "Automatic",
            "resolution_reason": route.get("reason"),
            "resolution_confidence": route.get("confidence") or "Medium",
            "snapshot_json": json.dumps(definition_snapshot or {"key": journey_payload["key"], "label": journey_payload.get("label"), "stages": [{k: row.get(k) for k in ("key","label","doctype","sequence")} for row in stages]}, sort_keys=True, default=str),
        })
        discovered = _evidence_rows(stages)
        merged = {(row.document_type, row.document_name, row.stage_key): row.as_dict() for row in (instance.get("evidence") or [])}
        for row in discovered:
            merged[(row["document_type"], row["document_name"], row["stage_key"])] = row
        instance.set("evidence", list(merged.values()))
        instance.flags.ignore_permissions = True
        instance.save() if exists else instance.insert()
        return instance.name
    except Exception:
        frappe.log_error(frappe.get_traceback(), "Document Journey Instance refresh failed")
        return None


def enrich_with_saved_instance(journey_payload, instance_name):
    result = deepcopy(journey_payload)
    if not instance_name:
        return result
    result["instance"] = instance_name
    result["saved_evidence"] = True
    return result
