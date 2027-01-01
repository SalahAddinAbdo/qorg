"""Idempotent provisioning of advisory built-in journey templates."""
from __future__ import annotations

import frappe
from frappe.utils import cint


def _completion_policy(doctype):
    if not frappe.db.exists("DocType", doctype):
        return "Any Linked Document"
    return "Submitted Document" if cint(frappe.get_meta(doctype).is_submittable) else "Saved Document"


def _reconcile_builtin_completion_policies(doc, journey_key):
    # Correct only the obsolete built-in policy without replacing the route,
    # user overrides, stage identities or transition configuration.
    status_stages = {
        "project_lifecycle": ("task", "Task"),
        "grant_lifecycle": ("budget", "Budget Line"),
    }
    target = status_stages.get(journey_key)
    if not target:
        return
    changed = False
    for row in doc.get("stages") or []:
        if (row.stage_key, row.document_type) == target and row.completion_policy == "Saved Document":
            row.completion_policy = "Workflow or Status"
            changed = True
    if changed:
        doc.flags.qorg_allow_builtin_update = True
        doc.save(ignore_permissions=True)


def provision_builtin_document_journeys():
    if not frappe.db.exists("DocType", "Document Journey"):
        return
    from qorg.qorg.experience.generic_journeys import GENERIC_JOURNEY_REGISTRY

    # Provision one explicit, safe special evidence adapter. Existing provider
    # records are never overwritten or dynamically invoked as arbitrary methods.
    if frappe.db.exists("DocType","Journey Provider") and not frappe.db.exists("Journey Provider","special_document_evidence"):
        from qorg.qorg.experience.journey_configuration import PROVIDER_METHOD
        frappe.get_doc({"doctype":"Journey Provider","provider_key":"special_document_evidence",
                        "label":"Related Document and Child Table Evidence","enabled":1,
                        "method":PROVIDER_METHOD,
                        "description":"Resolves supported child-table stages from readable parent documents."}).insert(ignore_permissions=True)
    default_roots = set()
    for journey_key, definition in GENERIC_JOURNEY_REGISTRY.items():
        available = [stage for stage in definition.get("stages", ()) if frappe.db.exists("DocType", stage.get("doctype"))]
        if not available:
            continue
        root = available[0]["doctype"]
        root_already_used = root in default_roots
        default_roots.add(root)
        existing = frappe.db.exists("Document Journey", journey_key)
        target_version = cint(definition.get("version")) or 1
        doc = frappe.get_doc("Document Journey", existing) if existing else frappe.new_doc("Document Journey")
        if existing and doc.definition_source not in (None, "", "Built-in"):
            continue
        # Preserve existing definitions; reconcile obsolete built-in completion policies once.
        if existing and doc.definition_source == "Built-in" and cint(doc.version) >= target_version:
            _reconcile_builtin_completion_policies(doc, journey_key)
            continue
        doc.flags.qorg_allow_builtin_update = True
        doc.journey_key = journey_key
        doc.label = definition.get("label") or journey_key.replace("_", " ").title()
        doc.reference_document_type = available[0]["doctype"]
        doc.journey_type = "Extended" if any(stage.get("kind") == "extension" for stage in available) else "Standard"
        if not existing:
            doc.enabled = 1
            # Do not steal the default from a configured customer route or
            # another shipped route when a template's root changes.
            other_default = frappe.db.exists("Document Journey", {
                "reference_document_type": root, "enabled": 1, "is_default": 1,
                "company": ["is", "not set"]})
            doc.is_default = 0 if root_already_used or other_default else 1
        elif doc.is_default and frappe.db.exists("Document Journey", {
                "reference_document_type": root, "enabled": 1, "is_default": 1,
                "company": ["is", "not set"], "name": ["!=", doc.name]}):
            doc.is_default = 0
        doc.description = "Built-in advisory route provisioned by QOrg. It monitors expected records and never blocks normal navigation."
        doc.definition_source = "Built-in"
        if not existing:
            doc.configuration_status = "Active"
            doc.priority = 100
        doc.guidance_only = 1
        doc.auto_build_transitions = 0
        doc.reconnect_policy = "Nearest Available"
        if not existing:
            doc.allow_customer_override = 1
        doc.version = target_version
        doc.set("stages", [])
        for index, stage in enumerate(available, 1):
            doc.append("stages", {
                "stage_key": stage["key"],
                "label": stage.get("label") or stage["doctype"],
                "document_type": stage["doctype"],
                "required_stage": 0 if stage.get("feature") else 1,
                "completion_policy": stage.get("completion_policy") or _completion_policy(stage["doctype"]),
                "stage_type": "Extension" if stage.get("kind") == "extension" else "Standard",
                "sequence": index * 10,
                "enabled": 1,
                "feature_key": stage.get("feature"),
                "parallel_group": stage.get("parallel_group"),
                "condition": stage.get("condition"),
            })
        doc.set("transitions", [])
        transitions = list(definition.get("transitions") or [])
        if not transitions:
            transitions = [{"from_stage": a["key"], "to_stage": b["key"], "transition_type": "Next", "priority": 100, "enabled": 1} for a, b in zip(available, available[1:])]
        valid_keys = {row.stage_key for row in doc.stages}
        for transition in transitions:
            if transition.get("from_stage") not in valid_keys or transition.get("to_stage") not in valid_keys:
                continue
            doc.append("transitions", {
                "from_stage": transition.get("from_stage"),
                "to_stage": transition.get("to_stage"),
                "transition_type": transition.get("transition_type") or "Next",
                "priority": cint(transition.get("priority")) or 100,
                "enabled": 1,
                "branch_key": transition.get("branch_key"),
                "parallel_group": transition.get("parallel_group"),
                "join_policy": transition.get("join_policy"),
                "condition": transition.get("condition"),
            })
        if existing:
            doc.save(ignore_permissions=True)
        else:
            doc.insert(ignore_permissions=True)
