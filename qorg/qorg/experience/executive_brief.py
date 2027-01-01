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


def workload_by_assignee(items):
    """Summarize only explicitly assigned records; operational alerts aren't unassigned staff work."""
    counts = {}
    for item in items:
        if not item.get("assignment_known"):
            continue
        key = item.get("assignee") or "__unassigned__"
        row = counts.setdefault(key, {"assignee": key, "open": 0, "overdue": 0, "critical": 0})
        row["open"] += 1
        if item.get("severity") in ("overdue", "critical"):
            row[item["severity"]] += 1
    return sorted(counts.values(), key=lambda row: (-row["overdue"], -row["critical"], -row["open"], row["assignee"]))


def build_executive_brief(company=None, user=None, *, include_all=False):
    user = user or frappe.session.user
    if user == "Guest" or user != frappe.session.user:
        frappe.throw(_("Please sign in to view the executive brief."), frappe.PermissionError)
    settings = effective_page_settings("executive-brief")
    if not settings.get("enable_executive_brief", True):
        return {"disabled": True, "settings": settings, "metrics": [], "attention": {"items": []}}
    company = validate_company(company, user)
    experience = get_effective_experience(company=company, user=user)
    from qorg.qorg.experience.page_modes import CONFIGURED_METRIC_MODE, visibility
    # Keep the existing response contract and KPI providers for registered
    # configured indicators; never query or render automatic native metrics.
    native_enabled = visibility(CONFIGURED_METRIC_MODE)['native']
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
        for key in ("workflow", "current_responsibility", "todo", "budget_alerts", "project_deliverables", "project_activities", "evaluation_assignments")
    ]
    # The executive view supervises all readable work, not the viewer's
    # individual approval roles or personal drafts.
    management_keys = {"workflow", "current_responsibility", "todo", "budget_alerts",
                       "project_deliverables", "project_activities", "evaluation_assignments"}
    provider_config = [entry for entry in provider_config if
                       (entry.get("key") if isinstance(entry, dict) else entry) in management_keys]
    attention = (collect_attention({"user": user, "company": company, "scope": "management", "complete": True}, provider_config, limit=15)
                 if settings.get("executive_show_attention", True) else {"items": [], "counts": {}})
    attention["partial"] = any(row.get("status") == "error" for row in attention.get("diagnostics") or [])
    attention.pop("diagnostics", None)
    workload = workload_by_assignee(attention.get("all_items", attention.get("items", [])))
    if include_all:
        attention["items"] = attention.get("all_items", attention.get("items", []))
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
        "workload": workload,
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
def get_executive_brief(company=None, include_presentation=0):
    data = build_executive_brief(company=company, user=frappe.session.user)
    if str(include_presentation).lower() in ("1", "true"):
        from qorg.qorg.experience.page_presentation import attach_page_presentation
        return attach_page_presentation(data, "executive-brief")
    return data


@frappe.whitelist()
def get_executive_metric_definitions():
    frappe.only_for("System Manager")
    return {"contract_version": CONTRACT_VERSION, "definitions": KPI_DEFINITIONS}


@frappe.whitelist()
def get_attention_items(company=None, start=0, page_length=25, assignee=None):
    start, page_length = max(0, int(start or 0)), max(1, min(100, int(page_length or 25)))
    # Reuse the same saved configuration and permissions as Executive Brief.
    data = build_executive_brief(company=company, user=frappe.session.user, include_all=True)
    rows = (data.get("attention") or {}).get("items") or []
    if assignee:
        rows = [item for item in rows if item.get("assignment_known") and (item.get("assignee") or "__unassigned__") == assignee]
    return {"items": rows[start:start + page_length], "total": len(rows),
            "start": start, "page_length": page_length,
            "partial": bool((data.get("attention") or {}).get("partial"))}
