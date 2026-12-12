"""Safe migration and reconciliation for advisory document journeys."""
from __future__ import annotations

import hashlib
import json

import frappe
from frappe.utils import cint, now_datetime


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, default=str).encode()).hexdigest()


def migrate_document_journey_platform():
    """Idempotent migration entrypoint. Does not create historical instances."""
    from qorg.qorg.experience.journey_provisioning import provision_builtin_document_journeys

    provision_builtin_document_journeys()
    if not frappe.db.exists("DocType", "Document Journey"):
        return
    for name in frappe.get_all("Document Journey", pluck="name", limit_page_length=0):
        doc = frappe.get_doc("Document Journey", name)
        changed = False
        values = {
            "guidance_only": 1,
            "priority": cint(doc.priority) or 100,
            "version": cint(doc.version) or 1,
            "definition_source": doc.definition_source or "Customer",
            "configuration_status": doc.configuration_status or "Validated",
        }
        for fieldname, value in values.items():
            if doc.get(fieldname) != value:
                doc.set(fieldname, value); changed = True
        for index, row in enumerate(doc.stages or [], 1):
            if not row.sequence:
                row.sequence = index * 10; changed = True
            if row.required_stage is None:
                row.required_stage = 1; changed = True
            if not row.completion_policy:
                row.completion_policy = "Submitted Document" if frappe.get_meta(row.document_type).is_submittable else "Saved Document"; changed = True
        if changed:
            doc.flags.qorg_allow_builtin_update = True
            doc.save(ignore_permissions=True)


def reconcile_document_journey_instances(limit=200, dry_run=True):
    """Refresh existing instances only. Historical creation requires explicit root records."""
    if not frappe.db.exists("DocType", "Document Journey Instance"):
        return {"ok": False, "reason": "Document Journey Instance is not installed", "checked": 0}
    rows = frappe.get_all("Document Journey Instance", fields=["name", "root_document_type", "root_document"], limit_page_length=cint(limit) or 200)
    result = {"ok": True, "dry_run": bool(dry_run), "checked": 0, "refreshed": 0, "missing_roots": [], "failed": []}
    from qorg.qorg.experience.generic_journeys import get_document_journey_payload
    for row in rows:
        result["checked"] += 1
        if not frappe.db.exists(row.root_document_type, row.root_document):
            result["missing_roots"].append(row.name); continue
        if dry_run:
            continue
        try:
            get_document_journey_payload(row.root_document_type, row.root_document, persist=True)
            result["refreshed"] += 1
        except Exception:
            result["failed"].append({"name": row.name, "error": frappe.get_traceback()})
    result["ok"] = not result["failed"]
    return result


def snapshot_runtime_state():
    if not frappe.db.exists("DocType", "Document Journey"):
        return {"installed": False}
    definitions = frappe.get_all("Document Journey", fields=["name", "journey_key", "version", "definition_source", "modified"], order_by="name asc", limit_page_length=0)
    instances = frappe.get_all("Document Journey Instance", fields=["name", "journey", "root_document_type", "root_document", "route_key", "current_state", "modified"], order_by="name asc", limit_page_length=0) if frappe.db.exists("DocType", "Document Journey Instance") else []
    payload = {"definitions": definitions, "instances": instances}
    return {"installed": True, "captured_on": now_datetime(), "hash": _hash(payload), **payload}


@frappe.whitelist()
def reconcile(limit=200, dry_run=1):
    frappe.only_for("System Manager")
    return reconcile_document_journey_instances(limit=limit, dry_run=bool(cint(dry_run)))
