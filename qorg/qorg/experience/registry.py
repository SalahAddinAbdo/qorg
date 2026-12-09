"""Declarative feature metadata used by QOrg experience surfaces.

This registry does not replace the enterprise-foundation feature engine. It
maps existing canonical settings to UI surfaces, journey stages, dependencies,
and safe fallbacks without duplicating business state.
"""
from __future__ import annotations

from copy import deepcopy

STANDARD_ONLY = "Standard Only"
HIDE = "Hide"

FEATURE_REGISTRY = {
    "design_system": {
        "label": "QOrg Design System",
        "source": {"type": "feature_row", "key": "design_system"},
        "scope": "Site/Company",
        "surfaces": ("desk", "web", "login", "portal"),
        "fallback": STANDARD_ONLY,
    },
    "budget_control": {
        "label": "Budget Control",
        "source": {"type": "company_field", "fieldname": "enable_budget_control", "default": 0},
        "scope": "Company",
        "surfaces": ("smart_home", "workspace", "form", "journey", "brief"),
        "journey_stages": ("budget_availability", "commitment_control"),
        "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "payroll_allocation": {
        "label": "Payroll Workforce Allocation",
        "source": {"type": "company_field", "fieldname": "enable_payroll_allocation", "default": 0},
        "scope": "Company",
        "surfaces": ("workspace", "form", "journey", "brief"),
        "journey_stages": ("workforce_allocation", "liability_dimensions"),
        "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "service_allowance": {
        "label": "Service Allowance",
        "source": {"type": "company_field", "fieldname": "enable_service_allowance", "default": 1},
        "scope": "Company",
        "surfaces": ("workspace", "form", "journey"),
        "journey_stages": ("service_allowance" ,),
        "fallback": HIDE,
        "required_doctypes": ("Company Feature Settings",),
    },
    "shared_cost_allocation": {
        "label": "Shared Cost Allocation",
        "source": {"type": "company_field", "fieldname": "enable_shared_cost_allocation", "default": 0},
        "scope": "Company",
        "surfaces": ("workspace", "form", "journey", "brief"),
        "journey_stages": ("shared_cost_allocation", "allocation_closeout_check"),
        "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "inventory_acceptance": {
        "label": "Inventory Acceptance Controls",
        "source": {"type": "company_field", "fieldname": "enable_inventory_acceptance_controls", "default": 0},
        "scope": "Company", "surfaces": ("form", "journey"), "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "grants_controls": {
        "label": "Grant Controls",
        "source": {"type": "company_field", "fieldname": "enable_grants_controls", "default": 0},
        "scope": "Company", "surfaces": ("workspace", "form", "journey", "brief"), "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "project_results_framework": {
        "label": "Project Results and Workplan Controls",
        "source": {"type": "company_field", "fieldname": "enable_project_results_framework", "default": 0},
        "scope": "Company", "surfaces": ("workspace", "form", "journey"), "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "extended_employee_lifecycle": {
        "label": "Extended Employee Lifecycle",
        "source": {"type": "company_field", "fieldname": "enable_extended_employee_lifecycle", "default": 0},
        "scope": "Company", "surfaces": ("workspace", "form", "journey"), "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "asset_custody": {
        "label": "Asset Custody Controls",
        "source": {"type": "company_field", "fieldname": "enable_asset_custody_controls", "default": 0},
        "scope": "Company", "surfaces": ("workspace", "form", "journey"), "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "extended_procurement": {
        "label": "Extended Procurement",
        "source": {"type": "feature_row", "key": "extended_procurement"},
        "scope": "Site/Company",
        "surfaces": ("smart_home", "workspace", "form", "journey", "portal", "brief"),
        "journey_stages": ("procurement_plan", "solicitation", "bid_opening", "technical_evaluation", "financial_evaluation", "award_recommendation", "inspection", "closeout"),
        "fallback": STANDARD_ONLY,
    },
    "procurement_controls": {
        "label": "Procurement Controls",
        "source": {"type": "company_field", "fieldname": "enable_procurement_controls", "default": 0, "global_doctype": "Buying Settings", "global_fieldname": "qorg_enable_extended_procurement"},
        "scope": "Company",
        "dependencies": ("extended_procurement",),
        "surfaces": ("workspace", "form", "journey", "brief"),
        "journey_stages": ("policy_check", "approval_control"),
        "fallback": STANDARD_ONLY,
        "required_doctypes": ("Company Feature Settings",),
    },
    "procurement_portal": {
        "label": "Procurement Portal",
        "source": {"type": "feature_row", "key": "procurement_portal"},
        "scope": "Site/Company",
        "dependencies": ("extended_procurement",),
        "surfaces": ("portal", "journey"),
        "fallback": HIDE,
    },
    "accountability_feedback": {
        "label": "Accountability and Feedback",
        "source": {"type": "feature_row", "key": "accountability_feedback"},
        "scope": "Site/Company",
        "surfaces": ("workspace", "form", "journey", "brief"),
        "fallback": STANDARD_ONLY,
    },
    "public_accountability_intake": {
        "label": "Public Accountability Intake",
        "source": {"type": "single_field", "doctype": "Accountability Settings", "fieldname": "enable_public_intake", "default": 0},
        "scope": "Site",
        "dependencies": ("accountability_feedback",),
        "surfaces": ("portal",),
        "fallback": HIDE,
        "required_doctypes": ("Accountability Settings",),
    },
    "public_accountability_tracking": {
        "label": "Public Accountability Tracking",
        "source": {"type": "single_field", "doctype": "Accountability Settings", "fieldname": "enable_public_tracking", "default": 0},
        "scope": "Site",
        "dependencies": ("accountability_feedback",),
        "surfaces": ("portal",),
        "fallback": HIDE,
        "required_doctypes": ("Accountability Settings",),
    },
}


def get_feature_definition(feature_key: str) -> dict | None:
    definition = FEATURE_REGISTRY.get(feature_key)
    return deepcopy(definition) if definition else None


def get_registry() -> dict:
    return deepcopy(FEATURE_REGISTRY)


def validate_registry() -> list[str]:
    issues: list[str] = []
    valid_sources = {"feature_row", "company_field", "single_field"}
    for key, definition in FEATURE_REGISTRY.items():
        source = definition.get("source") or {}
        if source.get("type") not in valid_sources:
            issues.append(f"{key}: unsupported source type")
        if not definition.get("scope"):
            issues.append(f"{key}: scope is required")
        if not definition.get("fallback"):
            issues.append(f"{key}: fallback is required")
        for dependency in definition.get("dependencies") or ():
            if dependency not in FEATURE_REGISTRY:
                issues.append(f"{key}: unknown dependency {dependency}")
    return issues
