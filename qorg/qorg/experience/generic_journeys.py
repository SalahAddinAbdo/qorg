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
from qorg.qorg.experience.journey_evidence import resolve_project_task_stage, resolve_stage_evidence, summarize_evidence, summarize_budget_line_evidence
from qorg.qorg.experience.journey_domain_adapters import resolve_domain_evidence
from qorg.qorg.experience.journey_governance import load_managed_definition, get_applicable_managed_definitions, apply_override
from qorg.qorg.experience.journey_route_resolver import resolve_route, apply_route_projection
from qorg.qorg.experience.journey_instance_service import persist_journey_instance, enrich_with_saved_instance
from qorg.qorg.experience.journey_progress import evaluate_progress
from qorg.qorg.experience.journey_verified_links import verified_stage_evidence, resolve_builtin_chain
from qorg.qorg.experience.journey_graph import project_transitions
from qorg.qorg.experience.journey_applicability import evaluate_applicability
from qorg.qorg.experience.journey_configuration import apply_conditions, resolve_root, get_provider_evidence

CONTRACT_VERSION = "generic-journey-v2"


def _stage(key, label, doctype, *, feature=None, kind="standard", completion_policy=None, condition=None):
    stage = {"key": key, "label": label, "doctype": doctype, "feature": feature, "kind": kind}
    if completion_policy:
        stage["completion_policy"] = completion_policy
    if condition:
        stage["condition"] = condition
    return stage


GENERIC_JOURNEY_REGISTRY = {
    "procure_to_pay": {
        "label": "Procure to Pay",
        "version": 2,
        "stages": (
            _stage("request", "Request", "Material Request"),
            _stage("stock_entry", "Stock Fulfilment", "Stock Entry"),
            _stage("process", "Procurement Setup", "Procurement Process", feature="extended_procurement", kind="extension", completion_policy="Workflow or Status"),
            _stage("solicitation", "Request for Quotation", "Request for Quotation"),
            _stage("submission", "Supplier Quotation", "Supplier Quotation"),
            _stage("notice", "Notice or Invitation", "Procurement Notice", feature="extended_procurement", kind="extension"),
            _stage("bid", "Submitted Bid", "Procurement Submission", feature="extended_procurement", kind="extension"),
            _stage("opening", "Bid Opening", "Procurement Bid Opening", feature="extended_procurement", kind="extension"),
            _stage("precheck", "Preliminary Evaluation", "Bid Precheck", feature="extended_procurement", kind="extension"),
            _stage("technical", "Technical Evaluation", "Technical Evaluation", feature="extended_procurement", kind="extension"),
            _stage("financial", "Financial Evaluation", "Financial Evaluation", feature="extended_procurement", kind="extension"),
            _stage("summary", "Evaluation Summary", "Evaluation Summary", feature="extended_procurement", kind="extension"),
            _stage("recommendation", "Award Recommendation", "Award Recommendation", feature="extended_procurement", kind="extension"),
            _stage("award", "Award Decision", "Award Decision", feature="extended_procurement", kind="extension"),
            _stage("contract", "Contract", "Contract", feature="extended_procurement", kind="extension"),
            _stage("framework", "Framework Agreement", "Framework Agreement", feature="extended_procurement", kind="extension"),
            _stage("call_off", "Framework Call Off", "Framework Call Off", feature="extended_procurement", kind="extension"),
            _stage("order", "Purchase Order", "Purchase Order"),
            _stage("receipt", "Receipt", "Purchase Receipt"),
            _stage("acceptance", "Acceptance", "Procure Acceptance", feature="inventory_acceptance", kind="extension"),
            _stage("invoice", "Purchase Invoice", "Purchase Invoice"),
            _stage("asset", "Asset Registration", "Asset"),
            _stage("payment", "Payment", "Payment Entry"),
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
        "version": 2,
        "project_cycle": "Budget Control",
        "stages": (
            _stage("project", "Project", "Project"),
            _stage("results", "Results Framework", "Project Result", feature="project_results_framework", kind="extension"),
            _stage("workplan", "Workplan", "Project Workplan Activity", feature="project_results_framework", kind="extension"),
            _stage("indicator", "Indicators", "Project Indicator", feature="project_results_framework", kind="extension"),
            _stage("progress", "Progress Update", "Project Progress Update", feature="project_results_framework", kind="extension"),
            _stage("task", "Tasks", "Task", completion_policy="Workflow or Status"),
            _stage("change", "Change Control", "Project Change Request", feature="budget_control", kind="extension"),
            _stage("closure", "Close-out", "Project Closure", kind="extension"),
        ),
    },
    "employee_lifecycle": {
        "label": "Employee Lifecycle",
        "version": 2,
        "stages": (
            _stage("applicant", "Applicant", "Job Applicant"),
            _stage("offer", "Offer", "Job Offer"),
            _stage("appointment", "Appointment", "Appointment Letter"),
            _stage("employee", "Employment", "Employee"),
            _stage("onboarding", "Onboarding", "Employee Onboarding", feature="extended_employee_lifecycle", kind="extension"),
            _stage("performance", "Performance", "Appraisal"),
            _stage("separation", "Separation", "Employee Separation", feature="extended_employee_lifecycle", kind="extension"),
            _stage("exit", "Exit Interview", "Exit Interview"),
        ),
    },
    "grant_lifecycle": {
        "label": "Grant Lifecycle",
        "version": 2,
        "stages": (
            _stage("agreement", "Funding Agreement", "Funding Agreement", feature="grants_controls", kind="extension"),
            _stage("installment", "Funding Installment", "Funding Installment", feature="grants_controls", kind="extension", completion_policy="Workflow or Status"),
            _stage("implementation", "Project", "Project"),
            _stage("budget", "Budget Line", "Budget Line", feature="budget_control", kind="extension", completion_policy="Workflow or Status"),
            _stage("reporting", "Compliance Deliverable", "Project Compliance Deliverable", feature="grants_controls", kind="extension"),
            _stage("closure", "Close-out", "Project Closure", kind="extension"),
        ),
    },
    "asset_lifecycle": {
        "label": "Asset Lifecycle",
        "version": 2,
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
        "version": 2,
        "stages": (
            _stage("request", "Vehicle Request", "Vehicle Request"),
            _stage("trip", "Vehicle Assignment and Trip", "Vehicle Trip", completion_policy="Workflow or Status"),
            _stage("inspection", "Inspection", "Vehicle Inspection"),
            _stage("fuel", "Fuel", "Trip Fuel"),
            _stage("incident", "Incident", "Trip Incident"),
            _stage("feedback", "Trip Feedback", "Trip Feedback"),
            _stage("log", "Vehicle Log", "Vehicle Log"),
        ),
    },
    "training_lifecycle": {
        "label": "Training Lifecycle",
        "version": 3,
        "stages": (
            _stage("need", "Training Need", "Training Need Request"),
            _stage("event", "Training Event", "Training Event"),
            _stage("assessment", "Assessment", "Training Assessment"),
            _stage("result", "Training Result", "Training Result"),
            _stage("follow_up", "Follow-up", "Training Follow-up"),
            _stage("development", "Development Action", "Development Action"),
        ),
    },
    "participation_lifecycle": {
        "label": "Participation Lifecycle",
        "version": 1,
        "stages": (
            _stage("application", "Application", "Participation Application", completion_policy="Workflow or Status"),
            _stage("assessment", "Assessment", "Participation Assessment", completion_policy="Workflow or Status"),
            _stage("engagement", "Engagement Activation", "Participation Engagement", completion_policy="Workflow or Status"),
            _stage("service", "Service Logs", "Participation Service Log", completion_policy="Workflow or Status"),
            _stage("evaluation", "Evaluation", "Participation Evaluation", completion_policy="Workflow or Status"),
            _stage("certificate", "Certificate", "Participation Certificate", completion_policy="Workflow or Status"),
        ),
        "transitions": (
            {"from_stage": "application", "to_stage": "assessment", "transition_type": "Next"},
            {"from_stage": "assessment", "to_stage": "engagement", "transition_type": "Next"},
            {"from_stage": "engagement", "to_stage": "service", "transition_type": "Parallel", "parallel_group": "participation_work"},
            {"from_stage": "engagement", "to_stage": "evaluation", "transition_type": "Parallel", "parallel_group": "participation_work"},
            {"from_stage": "evaluation", "to_stage": "certificate", "transition_type": "Next"},
        ),
    },
    "performance_evaluation": {
        "label": "Performance Evaluation",
        "version": 2,
        "stages": (
            _stage("type", "Evaluation Type", "Evaluation Type"),
            _stage("assignment", "Evaluation Assignment", "Evaluation Assignment"),
            _stage("feedback", "Evaluation Result", "Evaluation Result"),
            _stage("appraisal", "Appraisal", "Appraisal"),
        ),
    },
    "travel_and_settlement": {
        "label": "Travel and Settlement",
        "version": 3,
        "stages": (
            _stage("request", "Travel Request", "Travel Request"),
            _stage("fund", "Travel Fund", "Travel Fund", condition="not doc.journey_no_cost"),
            _stage("advance", "Employee Advance", "Employee Advance", condition="doc.journey_advance_expected"),
            _stage("vehicle_request", "Vehicle Request", "Vehicle Request", condition="doc.journey_vehicle_expected"),
            _stage("trip", "Vehicle Trip", "Vehicle Trip", condition="doc.journey_vehicle_expected"),
            _stage("report", "Travel Report", "Travel Report"),
            _stage("expense", "Expense Claim", "Expense Claim", condition="not doc.journey_no_cost"),
            _stage("payment", "Payment", "Payment Entry", condition="not doc.journey_no_cost"),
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
        "version": 2,
        "stages": (
            _stage("intake", "Case Intake and Resolution", "Accountability Case", completion_policy="Workflow or Status"),
            _stage("investigation", "Investigation", "Investigation Case"),
            _stage("action", "Corrective Action", "Corrective Action"),
            _stage("response", "Response", "Accountability Response Log"),
            _stage("follow_up", "Follow-up", "Accountability Follow-up"),
        ),
    },
    "expense_settlement": {
        "label": "Expense and Advance Settlement",
        "stages": (
            _stage("advance", "Employee Advance", "Employee Advance"),
            _stage("claim", "Expense Claim", "Expense Claim"),
            _stage("payment", "Payment Entry", "Payment Entry"),
        ),
    },
    "shared_cost_allocation": {
        "label": "Shared Cost Allocation",
        "stages": (
            _stage("rule", "Allocation Rule", "Shared Cost Allocation Rule", feature="shared_cost_allocation", kind="extension"),
            _stage("run", "Allocation Run", "Shared Cost Allocation Run", feature="shared_cost_allocation", kind="extension", completion_policy="Workflow or Status"),
            _stage("journal", "Journal Entry", "Journal Entry"),
        ),
    },
    "stock_handover": {
        "label": "Stock Issue and Handover",
        "stages": (
            _stage("request", "Stock Request", "Material Request"),
            _stage("entry", "Stock Entry", "Stock Entry"),
            _stage("handover", "Stock Handover", "Stock Handover", feature="inventory_acceptance", kind="extension", completion_policy="Workflow or Status"),
        ),
    },
    "physical_verification": {
        "label": "Physical Verification",
        "stages": (
            _stage("count", "Physical Verification", "Physical Verification", kind="extension", completion_policy="Workflow or Status"),
            _stage("reconciliation", "Stock Reconciliation", "Stock Reconciliation"),
        ),
    },

}


def _doctype_exists(doctype):
    return bool(doctype and frappe.db.exists("DocType", doctype))


def _company(doc):
    if doc.meta.has_field("company") and doc.get("company"):
        return doc.company
    project = _project(doc)
    if project and frappe.db.exists("Project", project):
        return frappe.db.get_value("Project", project, "company")
    return frappe.defaults.get_user_default("Company")


def _project(doc):
    if doc.doctype == "Project":
        return doc.name
    for field in ("project", "custom_project", "qorg_project"):
        value = doc.get(field) if doc.meta.has_field(field) else None
        if value and frappe.db.exists("Project", value) and frappe.has_permission("Project", "read", value):
            return value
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
        if states and states <= {"Cancelled"}:
            return "cancelled"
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
    actual_company = doc.get("company") or (frappe.db.get_value("Project",project,"company") if project else None)
    managed = dict(get_applicable_managed_definitions(doctype, actual_company, document=doc))
    candidates = []
    for key, builtin in _definitions_for(doctype):
        configured = managed.pop(key, None)
        if configured is None and frappe.db.exists("DocType", "Document Journey"):
            rows = frappe.get_all("Document Journey", filters={"journey_key": key}, fields=["company", "enabled"], limit_page_length=0)
            relevant = [row for row in rows if row.get("company") == actual_company] if actual_company else []
            relevant = relevant or [row for row in rows if not row.get("company")]
            # A saved definition is authoritative, even if disabled, retired,
            # invalid, or if this document type was deliberately removed.
            if relevant:
                continue
        candidates.append((key, configured or builtin))
    candidates.extend(managed.items())
    # Preserve the built-in order and append independent customer routes once.
    for key, definition in candidates:
        # Asset Lifecycle is not an applicable purchase route for an ordinary
        # Material Request without fixed-asset items.
        if doctype == "Material Request" and key == "asset_lifecycle" and definition.get("definition_source") != "Customer":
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
        if key == "stock_handover" and doctype == "Material Request" and doc.get("material_request_type") == "Purchase" and definition.get("definition_source") != "Customer":
            continue
        is_customer_route = definition.get("source") == "managed" and definition.get("definition_source") != "Built-in"
        is_project_summary = key == "project_lifecycle" and not is_customer_route
        full_stages = [stage for stage in definition["stages"] if _doctype_exists(stage["doctype"])]
        connected = None if is_project_summary else resolve_builtin_chain(
            doc, full_stages, key, definition=definition if is_customer_route else None)
        applicability = evaluate_applicability(doc, definition, connected=connected)
        if applicability["status"] == "not_applicable":
            continue
        root_doc = resolve_root(doc, definition, connected)
        definition = apply_conditions(definition, root_doc, connected, doctype)
        if not is_customer_route and doctype == "Payment Entry" and key in ("procure_to_pay", "order_to_cash"):
            party_type = doc.get("party_type")
            if (key == "procure_to_pay" and party_type != "Supplier") or (key == "order_to_cash" and party_type != "Customer"):
                continue
        if not is_customer_route and doctype == "Payment Entry" and key in ("expense_settlement", "travel_and_settlement", "service_allowance_accrual"):
            if not any(dt != "Payment Entry" and names for dt, names in (connected or {}).items()):
                continue
        if not is_customer_route and key == "asset_lifecycle" and doctype in ("Purchase Order", "Purchase Receipt"):
            from qorg.qorg.experience.journey_route_resolver import _material_request_has_asset
            if not (connected or {}).get("Asset") and not any(
                _material_request_has_asset(frappe.get_doc("Material Request", request))
                for request in (connected or {}).get("Material Request", ())
            ) and not any(row.get("is_fixed_asset") for row in doc.get("items") or []):
                continue
        route_resolution = resolve_route(doc, key, definition, connected=connected)
        definition = apply_route_projection(definition, route_resolution)
        stages = [_resolve_stage(stage, definition.get("company") or company) for stage in definition["stages"]]
        for stage in stages:
            if not stage["available"] and (connected or {}).get(stage["doctype"]):
                stage["available"] = True
                stage["historical_evidence_only"] = True
        stages = [stage for stage in stages if stage["available"]]
        if not stages or not any(stage["doctype"] == doctype for stage in stages):
            continue
        definition["transitions"] = project_transitions(stages, definition.get("transitions") or [], strict=definition.get("reconnect_policy") == "Strict")
        project_evidence = _project_evidence(project, definition) if is_project_summary else {}
        if is_customer_route:
            direct_evidence = verified_stage_evidence(doc, stages, connected=connected)
        elif is_project_summary:
            root = frappe.get_doc("Project", project) if project and frappe.has_permission("Project", "read", project) else doc
            direct_evidence = resolve_stage_evidence(root, stages)
            if root.doctype != doc.doctype:
                for stage_key, records in resolve_stage_evidence(doc, stages).items():
                    existing = direct_evidence.setdefault(stage_key, [])
                    known = {(item.get("doctype"), item.get("name")) for item in existing}
                    existing.extend(item for item in records if (item.get("doctype"), item.get("name")) not in known)
        else:
            direct_evidence = verified_stage_evidence(doc, stages, connected=connected)
            # Child-table stages belong to their readable parent, not to an
            # independently navigable child DocType.
            if key in ("fleet_lifecycle", "grant_lifecycle", "travel_and_settlement"):
                parent_type = {"fleet_lifecycle": "Vehicle Trip", "grant_lifecycle": "Funding Agreement",
                               "travel_and_settlement": "Travel Request"}[key]
                for parent_name in (connected or {}).get(parent_type, ()):
                    parent = frappe.get_doc(parent_type, parent_name)
                    for stage_key, items in resolve_domain_evidence(key, parent, stages).items():
                        direct_evidence.setdefault(stage_key, []).extend(items)
        provider_evidence, provider_status = get_provider_evidence(doc, definition, stages, connected)
        for stage in stages:
            key_stage = stage["key"]
            if stage.get("completion_policy") == "Provider Result":
                # An unavailable provider must not count ordinary evidence as a
                # completed provider-backed stage.
                stage["provider_status"] = provider_status
                items = provider_evidence.get(key_stage, []) if provider_status == "available" else []
                stage["provider_completed_state"] = summarize_evidence(items, "All Linked Documents")
                direct_evidence.setdefault(key_stage, []).extend(items)
                if provider_status != "available":
                    stage["provider_unavailable"] = True
            elif provider_evidence.get(key_stage):
                direct_evidence.setdefault(key_stage, []).extend(provider_evidence[key_stage])
        for index, stage in enumerate(stages):
            stage["sequence"] = (index + 1) * 10
            stage["is_current_document"] = any(item.get("doctype") == doctype and item.get("name") == name
                                                for item in direct_evidence.get(stage["key"], ()))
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
                stage["state"] = (stage.get("provider_completed_state") or "available") if stage.get("completion_policy") == "Provider Result" else summarize_evidence(stage_items, stage.get("completion_policy"))
                if key == "grant_lifecycle" and not is_customer_route and stage["key"] == "budget" and stage["doctype"] == "Budget Line" and stage.get("completion_policy") in (None, "Saved Document", "Workflow or Status"):
                    stage["state"] = summarize_budget_line_evidence(stage_items)
                stage["count"] = len(stage_items)
                stage["evidence"] = stage_items
            else:
                stage["state"] = _stage_state(stage, doctype if stage["is_current_document"] else None, project_evidence)
                stage["count"] = int((project_evidence.get(stage["key"]) or {}).get("count") or 0)
                stage["evidence"] = []
        progress = evaluate_progress(
            stages, doctype, definition.get("transitions") or [],
            strict=definition.get("reconnect_policy") == "Strict",
            require_prior_evidence_for=("closure",) if key == "grant_lifecycle" and not is_customer_route else (),
        )
        stages = progress["stages"]
        journey_payload = {
            "key": key,
            "label": definition["label"],
            "mode": "Extended" if any(stage["kind"] == "extension" for stage in stages) else "Standard Only",
            "current_stage": progress["current_stage"],
            "viewed_stage": next((stage["key"] for stage in stages if stage.get("is_current_document")), None),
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
            "definition_name": definition.get("definition_name"),
            "priority": definition.get("priority") or 100,
            "is_default": bool(definition.get("is_default")),
            "company_specific": bool(definition.get("company")),
            "provider_status": provider_status,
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
    journeys.sort(key=lambda row: (0 if row.get("applicability_status") == "applicable" else 1,
                                   0 if row.get("company_specific") else 1,
                                   0 if row.get("applicability_status") != "applicable" and row.get("is_default") else 1,
                                   int(row.get("priority") or 100)))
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
