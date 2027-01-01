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

DEFAULT_PROVIDERS = ("workflow", "todo", "current_responsibility", "workflow_current_user", "evaluation_assignments", "owned_workflow_drafts", "shared_review", "mentioned_review", "budget_alerts", "project_activities", "project_deliverables")



SECTION_KEYS = {"My Responsibilities": "responsibility", "Needs Attention": "attention",
                "More Work Categories": "more", "Review Requests": "review"}


def work_section(item, sections):
    providers = set(item.get("source_providers", [item.get("provider")]))
    # A pending assignment takes precedence over review-only sources on
    # the same document. An explicit configured section takes precedence
    # over severity; overdue remains available through its own filter.
    actionable = providers - {"shared_review", "mentioned_review"}
    relevant = actionable or providers
    configured = {SECTION_KEYS[sections[key]] for key in relevant
                  if sections.get(key) in SECTION_KEYS}
    for section in ("attention", "responsibility", "more", "review"):
        if section in configured:
            return section
    if not actionable:
        return "review"
    if item.get("severity") in ("critical", "overdue"):
        return "attention"
    return "responsibility"


def section_views(items, sections, limits):
    """One partition for full totals, bounded previews and filtered dialogs."""
    counts, previews, usage = {}, {}, {}
    for item in items:
        item["work_section"] = section = work_section(item, sections)
        providers = item.get("source_providers", [item.get("provider")])
        for category in dict.fromkeys(["all", *providers] +
                                      (["overdue"] if item.get("severity") == "overdue" else [])):
            tally = counts.setdefault(category, {key: 0 for key in SECTION_KEYS.values()})
            tally[section] += 1
            rows = previews.setdefault(category, {}).setdefault(section, [])
            if len(rows) >= 8:
                continue
            candidates = providers if category in ("all", "overdue") else [category]
            eligible = next((key for key in candidates
                             if usage.get((category, section, key), 0) < limits.get(key, 8)), None)
            if eligible is not None:
                rows.append(item)
                slot = (category, section, eligible)
                usage[slot] = usage.get(slot, 0) + 1
    return counts, previews


def build_my_work(*, company=None, user=None, limit=30, include_all=False):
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
        # An explicit profile controls its selected sources without additions.
    configured_work = []
    configured_rows_present = False
    if frappe.db.exists('DocType', 'Work Content'):
        try:
            presentation = frappe.get_single('Experience Settings')
            rows = presentation.get('my_work_content') or []
            if rows:
                configured_rows_present = True
                from qorg.qorg.experience.attention import get_provider_registry
                registry = get_provider_registry()
                seen = set()
                for row in rows:
                    if not row.get('enabled'):
                        continue
                    definition_name = row.get('widget_definition')
                    if not definition_name or not frappe.db.exists('Widget Definition', definition_name):
                        continue
                    definition = frappe.get_doc('Widget Definition', definition_name)
                    key = definition.get('work_provider_key')
                    from qorg.qorg.experience.widget_registry import definition_visible
                    if (not definition_visible(definition, surface='my-work-center', user=user, company=company) or row.get('section') not in SECTION_KEYS
                            or key not in registry or key in seen
                            or definition.get('data_source_type') != 'Registered Provider'
                            or definition.get('widget_type') not in ('List', 'Attention')):
                        continue
                    seen.add(key)
                    configured_work.append({'key': key, 'label': definition.get('label') or registry[key].label,
                                            'section': row.get('section'), 'widget_definition': definition_name,
                                            'limit': max(1, min(50, int(definition.get('item_limit') or registry[key].default_limit)))})
                # An explicitly configured table may be entirely disabled: show no provider results.
                profile_limits = {entry.get('key') if isinstance(entry, dict) else entry: entry.get('limit') if isinstance(entry, dict) else None for entry in (selected or [])}
                selected = [{'key': entry['key'], 'limit': min(entry['limit'], int(profile_limits.get(entry['key']) or entry['limit']))}
                            for entry in configured_work if configured is None or entry['key'] in profile_limits]
        except (frappe.DoesNotExistError, frappe.PermissionError):
            configured_work = []
            if configured_rows_present:
                selected = []
    # Only query enabled categories; retain explicitly configured profile order.
    permitted = set()
    if settings.get("my_work_show_workflow", True):
        permitted.add("workflow")
    if settings.get("my_work_show_current_user_documents", True):
        permitted.update(("current_responsibility", "workflow_current_user"))
    if settings.get("my_work_show_owned_drafts", True):
        permitted.add("owned_workflow_drafts")
    if settings.get("my_work_show_tasks", True):
        permitted.update(("todo", "evaluation_assignments", "project_activities", "project_deliverables", "shared_review", "mentioned_review"))
    if settings.get("my_work_show_alerts", True):
        permitted.add("budget_alerts")
    # Page visibility switches apply to both native and configured work sources.
    selected = [entry for entry in selected if (entry.get("key") if isinstance(entry, dict) else entry) in permitted]
    if configured_rows_present:
        allowed = {entry.get("key") if isinstance(entry, dict) else entry for entry in selected}
        configured_work = [entry for entry in configured_work if entry['key'] in allowed]
    # Reuse existing provider registry and its document-level deduplication.
    attention = collect_attention({"user": user, "company": company, "scope": "personal", "complete": True}, selected, limit=limit)
    items = attention.get("items") or []
    all_items = attention.get("all_items", items)
    section_map = {row["key"]: row["section"] for row in configured_work}
    preview_limits = {entry["key"]: entry["limit"] for entry in selected if isinstance(entry, dict)}
    section_counts, section_previews = section_views(all_items, section_map, preview_limits)
    return {
        "settings": settings,
        "recent_activity": get_recent_activity(user=user, company=company)
            if settings.get("my_work_show_recent", True) else [],
        "generated_at": now_datetime(),
        "company": company,
        "profile": effective.get("profile"),
        "widgets": bind_page_widgets("my-work-center", user=user, company=company,
            profile=effective.get("profile"), data={"items": all_items}),
        "items": attention.get("all_items", items) if include_all else items,
        "total": attention.get("total", 0),
        "counts": attention.get("counts") or {},
        "provider_counts": attention.get("provider_counts") or {},
        "section_counts": section_counts,
        "section_previews": section_previews,
        "work_content": configured_work,
        "work_content_managed": configured_rows_present,
        "diagnostics": attention.get("diagnostics") or [],
        "contract_version": "my-work-v1",
    }


@frappe.whitelist()
def get_my_work(company=None, limit=30, include_presentation=0):
    data = build_my_work(company=company, user=frappe.session.user, limit=limit)
    if str(include_presentation).lower() in ("1", "true"):
        from qorg.qorg.experience.page_presentation import attach_page_presentation
        return attach_page_presentation(data, "my-work-center")
    return data


@frappe.whitelist()
def get_my_work_items(category="all", company=None, start=0, page_length=25, section=None):
    """Native Desk dialog endpoint; never trust a client-selected user or record filter."""
    start, page_length = max(0, int(start or 0)), max(1, min(100, int(page_length or 25)))
    data = build_my_work(company=company, user=frappe.session.user, include_all=True)
    rows = data.get("items") or []
    if category not in ("all", "overdue"):
        rows = [item for item in rows if category in item.get("source_providers", [item.get("provider")])]
    elif category == "overdue":
        rows = [item for item in rows if item.get("severity") == "overdue"]
    sections = {row["key"]: row["section"] for row in data.get("work_content") or []}
    if section in ("attention", "responsibility", "review", "more"):
        rows = [item for item in rows if work_section(item, sections) == section]
    return {"items": rows[start:start + page_length], "total": len(rows),
            "start": start, "page_length": page_length,
            "partial": any(row.get("status") == "error" for row in data.get("diagnostics") or [])}
