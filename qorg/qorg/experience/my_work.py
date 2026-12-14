"""Read-only, permission-aware My Work data contract.

This service does not create tasks, approvals or a parallel assignment table.
"""
from __future__ import annotations

import frappe
from qorg.qorg.experience.page_access import validate_company
from frappe.utils import now_datetime
from qorg.qorg.experience import attention_providers  # noqa: F401 (register providers)
from qorg.qorg.experience.attention import collect_attention
from qorg.qorg.experience.profile_service import get_effective_experience
from qorg.qorg.experience.page_configuration import effective_page_settings
from qorg.qorg.experience.widget_runtime import bind_page_widgets
from qorg.qorg.experience.recent_activity import get_recent_activity
from qorg.qorg.design_system.api import get_quick_create_menu

DEFAULT_PROVIDERS = ("workflow", "todo", "current_responsibility", "evaluation_assignments", "owned_workflow_drafts")


def build_my_work(*, company=None, user=None, limit=30):
    user = user or frappe.session.user
    if user == "Guest" or user != frappe.session.user:
        frappe.throw("Access denied", frappe.PermissionError)
    company = validate_company(company, user)
    limit = max(1, min(int(limit or 30), 100))
    settings = effective_page_settings("my-work-center")
    if not settings.get("enable_my_work", True):
        return {"items": [], "total": 0, "counts": {}, "provider_counts": {}, "settings": settings, "disabled": True}
    effective = get_effective_experience(company=company, user=user)
    configured = effective.get("attention_providers")
    if configured is None:
        selected = list(DEFAULT_PROVIDERS)
    else:
        # Respect explicit profile selection, including Disable All.
        selected = configured
    # Only query enabled categories; retain explicitly configured profile order.
    permitted = set()
    if settings.get("my_work_show_workflow", True):
        permitted.add("workflow")
        if settings.get("my_work_show_current_user_documents", True):
            permitted.add("current_responsibility")
            permitted.add("workflow_current_user")
    if settings.get("my_work_show_owned_drafts", True):
        permitted.add("owned_workflow_drafts")
    if settings.get("my_work_show_tasks", True):
        permitted.update(("todo", "evaluation_assignments", "project_activities", "project_deliverables"))
    if settings.get("my_work_show_alerts", True):
        permitted.add("budget_alerts")
    selected = [entry for entry in selected if (entry.get("key") if isinstance(entry, dict) else entry) in permitted]
    # Reuse existing provider registry and its document-level deduplication.
    attention = collect_attention({"user": user, "company": company}, selected, limit=limit)
    items = attention.get("items") or []
    return {
        "settings": settings,
        "quick_actions": (get_quick_create_menu().get("items") or [])[:12]
            if settings.get("my_work_show_actions", True) else [],
        "recent_activity": get_recent_activity(user=user, company=company)
            if settings.get("my_work_show_recent", True) else [],
        "generated_at": now_datetime(),
        "company": company,
        "profile": effective.get("profile"),
        "widgets": bind_page_widgets("my-work-center", user=user, company=company,
            profile=effective.get("profile"), data={"items": items}),
        "items": items,
        "total": attention.get("total", 0),
        "counts": attention.get("counts") or {},
        "provider_counts": attention.get("provider_counts") or {},
        "diagnostics": attention.get("diagnostics") or [],
        "contract_version": "my-work-v1",
    }


@frappe.whitelist()
def get_my_work(company=None, limit=30):
    return build_my_work(company=company, user=frappe.session.user, limit=limit)
