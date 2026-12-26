"""Declarative registry for project document-cycle discovery."""
from __future__ import annotations

PROCUREMENT_STAGES = (
    "request", "process", "solicitation", "submission", "opening", "evaluation",
    "award", "order_contract", "receipt_acceptance", "invoice", "payment", "closure",
)

# Parent links are authoritative direct relations. Child-table relations are resolved
# separately because one transaction may contain rows from several projects/sources.
PROCUREMENT_NODE_SPECS = (
    {"doctype": "Material Request", "stage": "request", "project_fields": ("project",), "date_fields": ("transaction_date", "schedule_date")},
    {"doctype": "Procurement Process", "stage": "process", "project_fields": ("project",), "links": (("material_request", "Material Request"),), "date_fields": ("creation", "submission_deadline")},
    {"doctype": "Procurement Notice", "stage": "solicitation", "links": (("procurement_process", "Procurement Process"),), "date_fields": ("creation",)},
    {"doctype": "Request for Quotation", "stage": "solicitation", "date_fields": ("transaction_date", "schedule_date")},
    {"doctype": "Procurement Submission", "stage": "submission", "links": (("procurement_process", "Procurement Process"), ("procurement_notice", "Procurement Notice")), "date_fields": ("submitted_at", "creation")},
    {"doctype": "Supplier Quotation", "stage": "submission", "date_fields": ("transaction_date", "valid_till")},
    {"doctype": "Procurement Bid Opening", "stage": "opening", "links": (("procurement_process", "Procurement Process"),), "date_fields": ("opening_date", "creation")},
    {"doctype": "Bid Precheck", "stage": "evaluation", "links": (("procurement_process", "Procurement Process"), ("submission", "Procurement Submission")), "date_fields": ("creation",)},
    {"doctype": "Procurement Clarification", "stage": "evaluation", "links": (("procurement_process", "Procurement Process"), ("submission", "Procurement Submission")), "date_fields": ("creation",)},
    {"doctype": "Award Decision", "stage": "award", "links": (("procurement_process", "Procurement Process"),), "date_fields": ("creation",)},
    {"doctype": "Purchase Order", "stage": "order_contract", "links": (("qorg_procurement_process", "Procurement Process"), ("qorg_award_decision", "Award Decision")), "date_fields": ("transaction_date", "schedule_date")},
    {"doctype": "Framework Agreement", "stage": "order_contract", "project_fields": ("project",), "links": (("procurement_process", "Procurement Process"),), "date_fields": ("start_date", "creation")},
    {"doctype": "Framework Call Off", "stage": "order_contract", "project_fields": ("project",), "links": (("framework_agreement", "Framework Agreement"),), "date_fields": ("transaction_date", "creation")},
    {"doctype": "Contract", "stage": "order_contract", "project_fields": ("qorg_project", "project"), "links": (("qorg_procurement_process", "Procurement Process"), ("qorg_award_decision", "Award Decision")), "date_fields": ("start_date", "creation")},
    {"doctype": "Contract Amendment", "stage": "order_contract", "links": (("contract", "Contract"),), "date_fields": ("effective_date", "creation")},
    {"doctype": "Work Commencement Notice", "stage": "order_contract", "project_fields": ("project",), "date_fields": ("commencement_date", "creation")},
    {"doctype": "Purchase Receipt", "stage": "receipt_acceptance", "date_fields": ("posting_date", "creation")},
    {"doctype": "Procure Acceptance", "stage": "receipt_acceptance", "project_fields": ("project",), "date_fields": ("acceptance_date", "creation")},
    {"doctype": "Stock Handover", "stage": "receipt_acceptance", "project_fields": ("project",), "date_fields": ("posting_date", "creation")},
    {"doctype": "Purchase Invoice", "stage": "invoice", "links": (("qorg_procurement_process", "Procurement Process"), ("qorg_award_decision", "Award Decision")), "date_fields": ("posting_date", "creation")},
    {"doctype": "Payment Entry", "stage": "payment", "date_fields": ("posting_date", "creation")},
    {"doctype": "Commitment Ledger", "stage": "closure", "project_fields": ("project",), "date_fields": ("posting_date", "creation")},
)

CHILD_RELATIONS = (
    # target parent, target child, target link, source doctype, edge label
    ("Request for Quotation", "Request for Quotation Item", "material_request", "Material Request", "requested_as_quotation"),
    ("Supplier Quotation", "Supplier Quotation Item", "request_for_quotation", "Request for Quotation", "quoted_against"),
    ("Supplier Quotation", "Supplier Quotation Item", "material_request", "Material Request", "quoted_against_request"),
    ("Purchase Order", "Purchase Order Item", "material_request", "Material Request", "ordered_from"),
    ("Purchase Order", "Purchase Order Item", "supplier_quotation", "Supplier Quotation", "ordered_from_quotation"),
    ("Purchase Receipt", "Purchase Receipt Item", "purchase_order", "Purchase Order", "received_against"),
    ("Purchase Invoice", "Purchase Invoice Item", "purchase_order", "Purchase Order", "invoiced_against_order"),
    ("Purchase Invoice", "Purchase Invoice Item", "purchase_receipt", "Purchase Receipt", "invoiced_against_receipt"),
)

PAYMENT_REFERENCE = ("Payment Entry", "Payment Entry Reference", "reference_doctype", "reference_name")

CYCLE_REGISTRY = {
    "Budget Control": {
        "stages": ("funding", "budget", "change", "commitment", "actual", "closure"),
        "nodes": (
            {"doctype": "Funding Agreement", "stage": "funding", "project_fields": ("project",), "date_fields": ("start_date", "creation")},
            {"doctype": "Budget Line", "stage": "budget", "project_fields": ("project",), "date_fields": ("creation",)},
            {"doctype": "Budget Transfer Audit", "stage": "change", "project_fields": ("project",), "links": (("project_change_request", "Project Change Request"),), "date_fields": ("creation",)},
            {"doctype": "Project Change Request", "stage": "change", "project_fields": ("project",), "date_fields": ("request_date", "creation")},
            {"doctype": "Commitment Ledger", "stage": "commitment", "project_fields": ("project",), "links": (("budget_line", "Budget Line"),), "date_fields": ("posting_date", "creation")},
            {"doctype": "Project Closure", "stage": "closure", "project_fields": ("project",), "date_fields": ("closure_date", "creation")},
        ),
    },
    "Contracts": {
        "stages": ("award", "contract", "amendment", "commencement", "milestone", "acceptance", "invoice", "payment"),
        "nodes": (
            {"doctype": "Award Decision", "stage": "award", "links": (("procurement_process", "Procurement Process"),), "date_fields": ("creation",)},
            {"doctype": "Contract", "stage": "contract", "project_fields": ("qorg_project", "project"), "links": (("qorg_award_decision", "Award Decision"),), "date_fields": ("start_date", "creation")},
            {"doctype": "Contract Amendment", "stage": "amendment", "links": (("contract", "Contract"),), "date_fields": ("effective_date", "creation")},
            {"doctype": "Work Commencement Notice", "stage": "commencement", "project_fields": ("project",), "links": (("contract", "Contract"),), "date_fields": ("commencement_date", "creation")},
            {"doctype": "Contract Milestone", "stage": "milestone", "project_fields": ("project",), "links": (("contract", "Contract"),), "date_fields": ("due_date", "creation")},
            {"doctype": "Procure Acceptance", "stage": "acceptance", "project_fields": ("project",), "links": (("contract", "Contract"),), "date_fields": ("acceptance_date", "creation")},
            {"doctype": "Purchase Invoice", "stage": "invoice", "project_fields": ("project",), "date_fields": ("posting_date", "creation")},
            {"doctype": "Payment Entry", "stage": "payment", "date_fields": ("posting_date", "creation")},
        ),
    },
    "Inventory and Assets": {
        "stages": ("request", "receipt", "movement", "handover", "asset", "custody", "verification", "incident"),
        "nodes": (
            {"doctype": "Material Request", "stage": "request", "project_fields": ("project",), "date_fields": ("transaction_date", "creation")},
            {"doctype": "Purchase Receipt", "stage": "receipt", "project_fields": ("project",), "date_fields": ("posting_date", "creation")},
            {"doctype": "Stock Entry", "stage": "movement", "project_fields": ("project",), "date_fields": ("posting_date", "creation")},
            {"doctype": "Stock Handover", "stage": "handover", "project_fields": ("project",), "links": (("stock_entry", "Stock Entry"), ("material_request", "Material Request")), "date_fields": ("posting_date", "creation")},
            {"doctype": "Asset", "stage": "asset", "project_fields": ("project",), "date_fields": ("purchase_date", "creation")},
            {"doctype": "Asset Custody", "stage": "custody", "project_fields": ("project",), "links": (("asset", "Asset"), ("asset_movement", "Asset Movement")), "date_fields": ("handover_date", "creation")},
            {"doctype": "Physical Verification", "stage": "verification", "project_fields": ("project",), "date_fields": ("verification_date", "creation")},
            {"doctype": "Asset Incident", "stage": "incident", "project_fields": ("project",), "links": (("asset", "Asset"), ("stock_handover", "Stock Handover"), ("asset_custody", "Asset Custody"), ("physical_verification", "Physical Verification")), "date_fields": ("incident_date", "creation")},
        ),
    },
}

CYCLE_REGISTRY["Project Delivery"] = {
    "stages": ("planning", "results", "activities", "tasks", "progress", "monitoring", "risk", "change", "closure"),
    "nodes": (
        {"doctype": "Project Result", "stage": "results", "project_fields": ("project",), "date_fields": ("creation",)},
        {"doctype": "Project Indicator", "stage": "monitoring", "project_fields": ("project",), "links": (("project_result", "Project Result"),), "date_fields": ("creation",)},
        {"doctype": "Project Workplan Activity", "stage": "activities", "project_fields": ("project",), "links": (("project_result", "Project Result"),), "date_fields": ("start_date", "creation")},
        {"doctype": "Task", "stage": "tasks", "project_fields": ("project",), "links": (("custom_project_workplan_activity", "Project Workplan Activity"),), "date_fields": ("exp_start_date", "creation")},
        {"doctype": "Project Progress Update", "stage": "progress", "project_fields": ("project",), "date_fields": ("reporting_date", "creation")},
        {"doctype": "Indicator Result Entry", "stage": "monitoring", "project_fields": ("project",), "links": (("project_indicator", "Project Indicator"),), "date_fields": ("result_date", "creation")},
        {"doctype": "Project Risk", "stage": "risk", "project_fields": ("project",), "links": (("related_output", "Project Result"), ("related_activity", "Project Workplan Activity"), ("related_indicator", "Project Indicator")), "date_fields": ("assessment_date", "creation")},
        {"doctype": "Project Change Request", "stage": "change", "project_fields": ("project",), "date_fields": ("request_date", "creation")},
        {"doctype": "Project Closure", "stage": "closure", "project_fields": ("project",), "date_fields": ("closure_date", "creation")},
    ),
}

CYCLE_REGISTRY["Workforce and Effort"] = {
    "stages": ("funding_plan", "assignment", "timesheet", "certification", "payroll", "distribution"),
    "child_seeds": (
        ("Workforce Funding Plan", "Workforce Funding Destination", "project"),
        ("Timesheet", "Timesheet Detail", "project"),
        ("Monthly Effort Certification", "Monthly Effort Certification Detail", "project"),
        ("Project", "Project Core Team Assignment", "parent"),
    ),
    "nodes": (
        {"doctype": "Workforce Funding Plan", "stage": "funding_plan", "date_fields": ("effective_from", "creation")},
        {"doctype": "Timesheet", "stage": "timesheet", "date_fields": ("start_date", "creation")},
        {"doctype": "Monthly Effort Certification", "stage": "certification", "date_fields": ("start_date", "creation")},
        {"doctype": "Payroll Entry", "stage": "payroll", "date_fields": ("posting_date", "creation")},
        {"doctype": "Cost Distribution Ledger", "stage": "distribution", "date_fields": ("posting_date", "creation")},
    ),
}


def available_cycle_names():
    return ("Procurement", *CYCLE_REGISTRY.keys())
