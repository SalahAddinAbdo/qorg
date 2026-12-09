"""Permission-aware explainable executive brief.

The brief is generated on demand for the current user. Every KPI uses
permission-filtered `frappe.get_list` or the existing attention framework.
No email is sent from this module until recipient and schedule settings are
provisioned and runtime accepted.
"""
from __future__ import annotations

from datetime import datetime
import frappe
from frappe import _
from frappe.utils import now_datetime

from qorg.qorg.experience.attention import collect_attention
from qorg.qorg.experience.profile_service import get_effective_experience
from qorg.qorg.experience.widget_registry import resolve_widgets, decorate

CONTRACT_VERSION = "executive-brief-v2"

KPI_DEFINITIONS = (
    {"key": "active_projects", "label": "Active Projects", "doctype": "Project", "filters": {"status": ["not in", ["Completed", "Cancelled"]]}, "definition": "Readable projects that are not completed or cancelled.", "route": ["List", "Project"]},
    {"key": "open_purchase_orders", "label": "Open Purchase Orders", "doctype": "Purchase Order", "filters": {"docstatus": 1, "status": ["not in", ["Completed", "Closed", "Cancelled"]]}, "definition": "Submitted purchase orders that remain open for receipt or billing.", "route": ["List", "Purchase Order"]},
    {"key": "outstanding_receivables", "label": "Outstanding Sales Invoices", "doctype": "Sales Invoice", "filters": {"docstatus": 1, "outstanding_amount": [">", 0]}, "definition": "Submitted sales invoices with an outstanding balance.", "route": ["List", "Sales Invoice"]},
    {"key": "asset_incidents", "label": "Open Asset Incidents", "doctype": "Asset Incident", "filters": {"incident_status": ["not in", ["Closed", "Cancelled"]]}, "definition": "Readable asset incidents that are not closed or cancelled.", "route": ["List", "Asset Incident"]},
    {"key": "travel_settlements", "label": "Pending Travel Settlements", "doctype": "Travel Report", "filters": {"settlement_status": ["in", ["Not Started", "Pending", "Recoverable"]]}, "definition": "Travel reports requiring settlement or recovery action.", "route": ["List", "Travel Report"]},
    {"key": "training_followups", "label": "Open Training Follow-ups", "doctype": "Training Follow-up", "filters": {"status": ["not in", ["Completed", "Cancelled"]]}, "definition": "Training follow-ups that remain open.", "route": ["List", "Training Follow-up"]},
)


def _company_filter(doctype, company):
    if not company or not frappe.db.exists("DocType", doctype):
        return {}
    meta = frappe.get_meta(doctype)
    return {"company": company} if meta.has_field("company") else {}


def _count(definition, company):
    doctype = definition["doctype"]
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return None
    filters = dict(definition.get("filters") or {})
    filters.update(_company_filter(doctype, company))
    # get_list applies role and user permissions. Only names are returned.
    rows = frappe.get_list(doctype, filters=filters, fields=["name"], limit_page_length=501)
    capped = len(rows) > 500
    return {
        "key": definition["key"],
        "label": definition["label"],
        "value": min(len(rows), 500),
        "display_value": "500+" if capped else str(len(rows)),
        "definition": definition["definition"],
        "scope": company or "Permitted records",
        "as_of": now_datetime(),
        "comparison": None,
        "trend": None,
        "route": definition["route"],
        "filters": filters,
        "capped": capped,
    }


def build_executive_brief(company=None, user=None):
    user = user or frappe.session.user
    if user == "Guest":
        frappe.throw(_("Please sign in to view the executive brief."), frappe.PermissionError)
    experience = get_effective_experience(company=company, user=user)
    metrics = [item for definition in KPI_DEFINITIONS if (item := _count(definition, company))]
    provider_config = experience.get("attention_providers") or [
        {"key": key, "limit": 5}
        for key in ("workflow", "budget_alerts", "project_deliverables", "project_activities", "evaluation_assignments")
    ]
    attention = collect_attention({"user": user, "company": company}, provider_config, limit=15)
    attention.pop("diagnostics", None)
    attention.pop("all_items", None)
    return {
        "contract_version": CONTRACT_VERSION,
        "generated_at": now_datetime(),
        "company": company,
        "profile": experience.get("profile"),
        "metrics": metrics,
        "attention": attention,
        "widget_registry": {"contract_version": "widget-contract-v1", "widgets": resolve_widgets(surface="executive-brief", user=user, company=company)},
        "widget_states": {"executive_metrics": decorate("executive_metrics", metrics), "attention_center": decorate("attention_center", attention.get("items") or [])},
        "explainability": {
            "permission_filtered": True,
            "comparison_status": "Unavailable until a persisted snapshot baseline is accepted.",
            "trend_status": "Unavailable until scheduled snapshots are accepted.",
        },
    }


@frappe.whitelist()
def get_executive_brief(company=None):
    return build_executive_brief(company=company, user=frappe.session.user)


@frappe.whitelist()
def get_executive_metric_definitions():
    frappe.only_for("System Manager")
    return {"contract_version": CONTRACT_VERSION, "definitions": KPI_DEFINITIONS}
