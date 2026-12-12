"""Low-cost lifecycle integration for advisory journey snapshots."""
from __future__ import annotations

import frappe


def _supported_doctypes():
    cached = frappe.cache().get_value("qorg:journey:root-doctypes")
    if cached:
        return set(cached)
    from qorg.qorg.experience.generic_journeys import GENERIC_JOURNEY_REGISTRY
    values = {definition.get("stages", ())[0].get("doctype") for definition in GENERIC_JOURNEY_REGISTRY.values() if definition.get("stages") and definition.get("stages", ())[0].get("doctype")}
    frappe.cache().set_value("qorg:journey:root-doctypes", sorted(values), expires_in_sec=3600)
    return values


def enqueue_refresh(doc, method=None):
    """Queue snapshot refresh when a journey root record changes.

    Downstream records remain visible through live evidence resolution. Persisted
    downstream refresh is handled by explicit reconciliation until a canonical
    root-link resolver is available for every domain.
    """
    if doc.doctype not in _supported_doctypes() or doc.is_new():
        return
    frappe.enqueue(
        "qorg.qorg.experience.journey_events.refresh_document_journeys",
        queue="short",
        enqueue_after_commit=True,
        job_id=f"qorg-journey-{doc.doctype}-{doc.name}",
        deduplicate=True,
        doctype=doc.doctype,
        name=doc.name,
    )


def refresh_document_journeys(doctype, name):
    if not frappe.db.exists(doctype, name):
        return
    from qorg.qorg.experience.generic_journeys import get_document_journey_payload
    from qorg.qorg.experience.journey_instance_service import persist_journey_instance
    doc = frappe.get_doc(doctype, name)
    payload = get_document_journey_payload(doctype, name, persist=False)
    for journey in payload.get("journeys") or []:
        persist_journey_instance(doc, journey)
