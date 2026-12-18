"""Permission-aware explainable executive brief.

The brief is generated on demand for the current user. Every KPI uses
permission-filtered `frappe.get_list` or the existing attention framework.
No email is sent from this module until recipient and schedule settings are
provisioned and runtime accepted.
"""
from __future__ import annotations

from datetime import datetime
import frappe
from qorg.qorg.experience.page_access import validate_company
from qorg.qorg.experience.indicator_filters import resolve_metric_filter
from frappe import _
from frappe.utils import now_datetime

from qorg.qorg.experience import attention_providers  # noqa: F401 (register providers)
from qorg.qorg.experience.attention import collect_attention
from qorg.qorg.experience.profile_service import get_effective_experience
from qorg.qorg.experience.widget_registry import resolve_widgets, decorate
from qorg.qorg.experience.widget_runtime import bind_page_widgets, allowed_page_widget_keys
from qorg.qorg.experience.page_configuration import effective_page_settings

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
    return {"company": company} if meta.has_field("company") else None


def _count(definition, company, *, user=None):
    doctype = definition["doctype"]
    if not frappe.db.exists("DocType", doctype) or not frappe.has_permission(doctype, "read"):
        return None
    filters = dict(definition.get("filters") or {})
    company_filters = _company_filter(doctype, company)
    # A selected company must not silently become an organization-wide count.
    if company and company_filters is None:
        return None
    filters.update(company_filters or {})
    try:
        additional = resolve_metric_filter(definition["key"], doctype, company=company, user=user or frappe.session.user)
    except (ValueError, TypeError):
        # Never silently remove a configured filter and broaden the KPI.
        return None
    if additional:
        for field, condition in additional.items():
            if field in filters:
                # Preserve mandatory base/company conditions, rather than overriding them.
                return None
            filters[field] = condition
    if any(not frappe.get_meta(doctype).has_field(field) and field not in ("docstatus", "name") for field in filters):
        return None
    # Frappe v16 permission-aware aggregate. Never cap a KPI at 500 records.
    # The same filters are returned for list navigation and chart distribution.
    try:
        counted = frappe.get_list(doctype, filters=filters,
                                  fields=[{"COUNT": "name", "as": "value"}],
                                  limit_page_length=1)
        value = int((counted[0].get("value") if counted else 0) or 0)
    except Exception:
        frappe.log_error(title=f"Executive metric count: {doctype}",
                         message=frappe.get_traceback())
        return None
    capped = False
    return {
        "key": definition["key"],
        "label": definition["label"],
        "value": value,
        "display_value": str(value),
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
    if user == "Guest" or user != frappe.session.user:
        frappe.throw(_("Please sign in to view the executive brief."), frappe.PermissionError)
    settings = effective_page_settings("executive-brief")
    if not settings.get("enable_executive_brief", True):
        return {"disabled": True, "settings": settings, "metrics": [], "attention": {"items": []}}
    company = validate_company(company, user)
    experience = get_effective_experience(company=company, user=user)
    from qorg.qorg.experience.page_modes import visibility
    presentation = frappe.get_cached_doc('Experience Settings')
    native_mode = presentation.get('executive_page_metrics_mode') or 'Extend Defaults'
    native_enabled = visibility(native_mode)['native']
    # Defaults remain independent of configured rows in Extend Defaults.
    metrics = ([item for definition in KPI_DEFINITIONS
                if (item := _count(definition, company, user=user))]
               if native_enabled and settings.get('executive_show_metrics', True) else [])
    # The built-in distribution is a native chart, not a configured Chart Widget.
    # Reuse the permission-filtered counts instead of querying them again.
    analytics_metrics = metrics if native_enabled and settings.get('executive_show_analytics', False) else []
    provider_config = experience.get("attention_providers")
    if provider_config is None:
        provider_config = [
        {"key": key, "limit": 5}
        for key in ("workflow", "budget_alerts", "project_deliverables", "project_activities", "evaluation_assignments")
    ]
    attention = (collect_attention({"user": user, "company": company}, provider_config, limit=15)
                 if settings.get("executive_show_attention", True) else {"items": [], "counts": {}})
    attention.pop("diagnostics", None)
    attention.pop("all_items", None)
    return {
        "settings": settings,
        "contract_version": CONTRACT_VERSION,
        "generated_at": now_datetime(),
        "company": company,
        "profile": experience.get("profile"),
        "metrics": metrics,
        "analytics": [{"key": metric["key"], "label": metric["label"],
                       "value": metric.get("value", 0), "display_value": metric.get("display_value"), "route": metric.get("route"),
                       "filters": metric.get("filters")}
                      for metric in analytics_metrics]
            if native_enabled and settings.get("executive_show_analytics", False) else [],
        "attention": attention,
        "allowed_widget_keys": allowed_page_widget_keys("executive-brief", user=user,
            company=company, profile=experience.get("profile")),
        "widgets": bind_page_widgets("executive-brief", user=user, company=company,
            profile=experience.get("profile"), data={"metrics": metrics, "items": attention.get("items") or []}),
        "widget_registry": {"contract_version": "widget-contract-v1", "widgets": resolve_widgets(surface="executive-brief", user=user, company=company, profile=experience.get("profile"))},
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
