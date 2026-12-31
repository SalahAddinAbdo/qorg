"""Permission-safe generic document journeys over standard and optional records.

Definitions are declarative. Standard ERPNext/HRMS stages form the backbone;
application stages are added only when their DocType exists and their canonical
company feature is enabled. No workflow state is changed by this module.
"""
from __future__ import annotations

from copy import deepcopy

import frappe
from frappe import _

from qorg.qorg.experience.service import resolve_experience_feature
from qorg.qorg.experience.journeys import get_project_journey
from qorg.qorg.experience.journey_evidence import resolve_project_task_stage, resolve_stage_evidence, summarize_evidence
from qorg.qorg.experience.journey_domain_adapters import resolve_domain_evidence
from qorg.qorg.experience.journey_governance import load_managed_definition, get_applicable_managed_definitions, apply_override
from qorg.qorg.experience.journey_route_resolver import resolve_route, apply_route_projection
from qorg.qorg.experience.journey_instance_service import persist_journey_instance, enrich_with_saved_instance
from qorg.qorg.experience.journey_progress import evaluate_progress
from qorg.qorg.experience.journey_verified_links import verified_stage_evidence
from qorg.qorg.experience.journey_applicability import evaluate_applicability

CONTRACT_VERSION = "generic-journey-v2"


def _stage(key, label, doctype, *, feature=None, kind="standard", completion_policy=None):
    stage = {"key": key, "label": label, "doctype": doctype, "feature": feature, "kind": kind}
    if completion_policy:
        stage["completion_policy"] = completion_policy
    return stage


GENERIC_JOURNEY_REGISTRY = {
    "procure_to_pay": {
        "label": "Procure to Pay",
        "project_cycle": "Procurement",
        "stages": (
            _stage("request", "Request", "Material Request"),
            _stage("process", "Procurement Process", "Procurement Process", feature="extended_procurement", kind="extension"),
            _stage("solicitation", "Solicitation", "Request for Quotation"),
            _stage("submission", "Supplier Quotation", "Supplier Quotation"),
            _stage("opening", "Bid Opening", "Procurement Bid Opening", feature="extended_procurement", kind="extension"),
            _stage("evaluation", "Evaluation", "Bid Evaluation", feature="extended_procurement", kind="extension"),
            _stage("award", "Award", "Award Decision", feature="extended_procurement", kind="extension"),
            _stage("order", "Purchase Order", "Purchase Order"),
            _stage("receipt", "Receipt", "Purchase Receipt"),
            _stage("acceptance", "Acceptance", "Procure Acceptance", feature="inventory_acceptance", kind="extension"),
            _stage("invoice", "Purchase Invoice", "Purchase Invoice"),
            _stage("payment", "Payment", "Payment Entry"),
            _stage("closure", "Close-out", "Procurement Closeout", feature="extended_procurement", kind="extension"),
        ),
    },
    "order_to_cash": {
        "label": "Order to Cash",
        "stages": (
            _stage("lead", "Lead", "Lead"),
            _stage("opportunity", "Opportunity", "Opportunity"),
            _stage("quotation", "Quotation", "Quotation"),
            _stage("order", "Sales Order", "Sales Order"),
            _stage("delivery", "Delivery", "Delivery Note"),
            _stage("invoice", "Sales Invoice", "Sales Invoice"),
            _stage("payment", "Payment", "Payment Entry"),
        ),
    },
    "project_lifecycle": {
        "label": "Project Lifecycle",
        "project_cycle": "Budget Control",
        "stages": (
            _stage("project", "Project", "Project"),
            _stage("results", "Results Framework", "Project Results Framework", feature="project_results_framework", kind="extension"),
            _stage("workplan", "Workplan", "Project Workplan", feature="project_results_framework", kind="extension"),
            _stage("activity", "Activities", "Project Activity", feature="project_results_framework", kind="extension"),
            _stage("task", "Tasks", "Task", completion_policy="Workflow or Status"),
            _stage("change", "Change Control", "Project Change Request", feature="budget_control", kind="extension"),
            _stage("closure", "Close-out", "Project Closure", feature="shared_cost_allocation", kind="extension"),
        ),
    },
    "employee_lifecycle": {
        "label": "Employee Lifecycle",
        "stages": (
            _stage("applicant", "Applicant", "Job Applicant"),
            _stage("offer", "Offer", "Job Offer"),
            _stage("employee", "Employment", "Employee"),
            _stage("onboarding", "Onboarding", "Employee Onboarding", feature="extended_employee_lifecycle", kind="extension"),
            _stage("performance", "Performance", "Appraisal"),
            _stage("separation", "Separation", "Employee Separation", feature="extended_employee_lifecycle", kind="extension"),
            _stage("exit", "Exit", "Employee Separation", kind="standard"),
        ),
    },
    "grant_lifecycle": {
        "label": "Grant Lifecycle",
        "project_cycle": "Budget Control",
        "stages": (
            _stage("opportunity", "Funding Opportunity", "Funding Opportunity", feature="grants_controls", kind="extension"),
            _stage("proposal", "Proposal", "Funding Proposal", feature="grants_controls", kind="extension"),
            _stage("agreement", "Funding Agreement", "Funding Agreement", feature="grants_controls", kind="extension"),
            _stage("budget", "Budget", "Budget"),
            _stage("implementation", "Implementation", "Project"),
            _stage("reporting", "Reporting", "Grant Report", feature="grants_controls", kind="extension"),
            _stage("closure", "Close-out", "Project Closure", feature="grants_controls", kind="extension"),
        ),
    },
    "asset_lifecycle": {
        "label": "Asset Lifecycle",
        "stages": (
            _stage("request", "Request", "Material Request"),
            _stage("purchase", "Purchase", "Purchase Order"),
            _stage("receipt", "Receipt", "Purchase Receipt"),
            _stage("asset", "Capitalization", "Asset"),
            _stage("custody", "Custody", "Asset Custody", feature="asset_custody", kind="extension"),
            _stage("incident", "Incident", "Asset Incident", feature="asset_custody", kind="extension"),
            _stage("repair", "Repair", "Asset Repair"),
            _stage("maintenance", "Maintenance", "Asset Maintenance"),
            _stage("movement", "Movement", "Asset Movement"),
            _stage("disposal", "Disposal", "Asset Disposal"),
        ),
    },
    "fleet_lifecycle": {
        "label": "Fleet and Vehicle Lifecycle",
        "stages": (
            _stage("request", "Vehicle Request", "Vehicle Request"),
            _stage("assignment", "Vehicle Assignment", "Vehicle Trip"),
            _stage("inspection", "Inspection", "Vehicle Inspection"),
            _stage("trip", "Trip", "Vehicle Trip"),
            _stage("fuel", "Fuel", "Trip Fuel"),
            _stage("incident", "Incident", "Trip Incident"),
            _stage("feedback", "Trip Feedback", "Trip Feedback"),
            _stage("maintenance", "Maintenance", "Vehicle Service"),
        ),
    },
    "training_lifecycle": {
        "label": "Training Lifecycle",
        "stages": (
            _stage("need", "Training Need", "Training Need Request"),
            _stage("event", "Training Event", "Training Event"),
            _stage("assessment", "Assessment", "Training Assessment"),
            _stage("result", "Training Result", "Training Result"),
            _stage("evaluation", "Participation Evaluation", "Participation Evaluation"),
            _stage("development", "Development Action", "Development Action"),
            _stage("follow_up", "Follow-up", "Training Follow-up"),
        ),
    },
    "performance_evaluation": {
        "label": "Performance Evaluation",
        "stages": (
            _stage("type", "Evaluation Type", "Evaluation Type"),
            _stage("assignment", "Evaluation Assignment", "Evaluation Assignment"),
            _stage("feedback", "Feedback", "Employee Performance Feedback"),
            _stage("appraisal", "Appraisal", "Appraisal"),
        ),
    },
    "travel_and_settlement": {
        "label": "Travel and Settlement",
        "stages": (
            _stage("request", "Travel Request", "Travel Request"),
            _stage("fund", "Travel Fund", "Travel Fund"),
            _stage("trip", "Vehicle Trip", "Vehicle Trip"),
            _stage("report", "Travel Report", "Travel Report"),
            _stage("expense", "Expense Claim", "Expense Claim"),
            _stage("payment", "Payment", "Payment Entry"),
        ),
    },
    "service_allowance_accrual": {
        "label": "Service Allowance Accrual",
        "stages": (
            _stage("accrual", "Accrual", "Service Allowance Accrual"),
            _stage("journal", "Accounting Entry", "Journal Entry"),
            _stage("payment", "Payment", "Payment Entry"),
        ),
    },
    "accountability_lifecycle": {
        "label": "Accountability Lifecycle",
        "stages": (
            _stage("intake", "Intake", "Accountability Case"),
            _stage("triage", "Triage", "Case Triage"),
            _stage("investigation", "Investigation", "Investigation Case"),
            _stage("action", "Corrective Action", "Corrective Action"),
            _stage("appeal", "Appeal", "Accountability Appeal"),
            _stage("closure", "Closure", "Accountability Case"),
        ),
    },
}


def _doctype_exists(doctype):
    return bool(doctype and frappe.db.exists("DocType", doctype))


def _company(doc):
    if doc.meta.has_field("company") and doc.get("company"):
        return doc.company
    project = doc.get("project") if doc.meta.has_field("project") else None
    if project and frappe.db.exists("Project", project):
        return frappe.db.get_value("Project", project, "company")
    return frappe.defaults.get_user_default("Company")


def _project(doc):
    if doc.doctype == "Project":
        return doc.name
    if doc.meta.has_field("project") and doc.get("project") and frappe.db.exists("Project", doc.project):
        return doc.project
    return None


def _resolve_stage(stage, company):
    resolved = deepcopy(stage)
    resolved["available"] = _doctype_exists(stage["doctype"])
    feature = stage.get("feature")
    if feature:
        result = resolve_experience_feature(feature, company)
        resolved["feature_resolution"] = {
            "key": feature,
            "enabled": bool(result.get("enabled")),
            "fallback": result.get("fallback"),
        }
        resolved["available"] = resolved["available"] and bool(result.get("enabled"))
    return resolved


def _definitions_for(doctype):
    return [
        (key, definition)
        for key, definition in GENERIC_JOURNEY_REGISTRY.items()
        if any(stage["doctype"] == doctype for stage in definition["stages"])
    ]


def _project_evidence(project, definition):
    cycle = definition.get("project_cycle")
    if not project or not cycle:
        return {}
    try:
        graph = get_project_journey(project, cycle)
    except Exception:
        return {}
    evidence = {}
    for node in graph.get("nodes") or []:
        stage = node.get("stage")
        if not stage:
            continue
        item = evidence.setdefault(stage, {"count": 0, "states": set()})
        item["count"] += 1
        item["states"].add(node.get("normalized_status") or "Pending")
    return evidence


def _stage_state(stage, current_doctype, evidence):
    item = evidence.get(stage["key"])
    if item:
        states = item["states"]
        if states and states <= {"Completed", "Cancelled"}:
            return "completed"
        if "Blocked" in states or "Rejected" in states:
            return "blocked"
        return "active"
    if stage["doctype"] == current_doctype:
        return "active"
    return "available"


def get_document_journey_payload(doctype, name, persist=False):
    if not doctype or not name or not frappe.db.exists(doctype, name):
        frappe.throw(_("Document {0} {1} does not exist.").format(doctype or "", name or ""), frappe.DoesNotExistError)
    if not frappe.has_permission(doctype, "read", name):
        frappe.throw(_("You are not permitted to read {0} {1}.").format(doctype, name), frappe.PermissionError)

    doc = frappe.get_doc(doctype, name)
    company, project = _company(doc), _project(doc)
    journeys = []
    managed = dict(get_applicable_managed_definitions(doctype, company))
    candidates = []
    for key, builtin in _definitions_for(doctype):
        candidates.append((key, managed.pop(key, None) or builtin))
    candidates.extend(managed.items())
    # Preserve the built-in order and append independent customer routes once.
    for key, definition in candidates:
        # Asset Lifecycle is not an applicable purchase route for an ordinary
        # Material Request without fixed-asset items.
        if doctype == "Material Request" and key == "asset_lifecycle":
            from qorg.qorg.experience.journey_route_resolver import _material_request_has_asset
            if not _material_request_has_asset(doc):
                continue
        try:
            from qorg.qorg.experience.profile_service import get_effective_experience
            experience = get_effective_experience(company=company)
            override = next((row for row in experience.get("journey_profiles", []) if row.get("journey") == key), None)
            if override:
                definition, definition["profile_override"] = apply_override(definition, override)
        except Exception:
            frappe.log_error(frappe.get_traceback(), "Journey profile override resolution failed")
        applicability = evaluate_applicability(doc, definition)
        if applicability["status"] == "not_applicable":
            continue
        route_resolution = resolve_route(doc, key, definition)
        definition = apply_route_projection(definition, route_resolution)
        stages = [_resolve_stage(stage, company) for stage in definition["stages"]]
        stages = [stage for stage in stages if stage["available"]]
        if not stages:
            continue
        is_customer_route = definition.get("source") == "managed" and key not in GENERIC_JOURNEY_REGISTRY
        if is_customer_route:
            project_evidence = {}
            direct_evidence = verified_stage_evidence(doc, stages)
        else:
            project_evidence = _project_evidence(project, definition)
            direct_evidence = resolve_stage_evidence(doc, stages)
            domain_evidence = resolve_domain_evidence(key, doc, stages)
            for stage_key, items in domain_evidence.items():
                direct_evidence.setdefault(stage_key, []).extend(items)
        for index, stage in enumerate(stages):
            stage["sequence"] = (index + 1) * 10
            if (
                key == "project_lifecycle"
                and (definition.get("source") != "managed" or definition.get("definition_source") == "Built-in")
                and stage["key"] == "task" and stage["doctype"] == "Task"
                and stage.get("completion_policy") in (None, "Saved Document", "Workflow or Status")
            ):
                stage.update(resolve_project_task_stage(doc, project))
                continue
            stage_items = direct_evidence.get(stage["key"]) or []
            if stage_items:
                stage["state"] = summarize_evidence(stage_items, stage.get("completion_policy"))
                stage["count"] = len(stage_items)
                stage["evidence"] = stage_items
            else:
                stage["state"] = _stage_state(stage, doctype, project_evidence)
                stage["count"] = int((project_evidence.get(stage["key"]) or {}).get("count") or 0)
                stage["evidence"] = []
        progress = evaluate_progress(stages, doctype, definition.get("transitions") or [])
        stages = progress["stages"]
        journey_payload = {
            "key": key,
            "label": definition["label"],
            "mode": "Extended" if any(stage["kind"] == "extension" for stage in stages) else "Standard Only",
            "current_stage": progress["current_stage"],
            "current_stage_label": progress["current_stage_label"],
            "current_position": progress["current_position"],
            "total_stages": progress["total_stages"],
            "completed_stages": progress["completed_stages"],
            "progress_percent": progress["progress_percent"],
            "progress_counts": progress["counts"],
            "graph": progress["graph"],
            "stages": stages,
            "transitions": list(definition.get("transitions") or []),
            "definition_source": definition.get("source", "code"),
            "definition_version": definition.get("version"),
            "profile_override": definition.get("profile_override"),
            "relationship_status": ("Confirmed Document Links" if any(stage.get("evidence") for stage in stages if stage.get("doctype") != doctype)
                                    else "Unconfirmed: no related documents found") if is_customer_route else "Built-in Evidence Resolution",
            "route": route_resolution,
            "applicability": applicability,
            "applicability_status": applicability["status"],
            "guidance_only": True,
            "blocking": False,
        }
        if persist:
            instance_name = persist_journey_instance(doc, journey_payload, definition)
            journeys.append(enrich_with_saved_instance(journey_payload, instance_name))
        else:
            journeys.append(journey_payload)
    return {
        "contract_version": CONTRACT_VERSION,
        "doctype": doctype,
        "name": name,
        "company": company,
        "project": project,
        "journeys": journeys,
    }


@frappe.whitelist()
def get_document_journeys(doctype, name):
    return get_document_journey_payload(doctype, name)


@frappe.whitelist()
def get_generic_journey_registry():
    frappe.only_for("System Manager")
    return {"contract_version": CONTRACT_VERSION, "journeys": deepcopy(GENERIC_JOURNEY_REGISTRY)}
