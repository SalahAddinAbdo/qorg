"""Read-only reconciliation of native My Work counters and page metric rows.

This module never writes Experience Settings, and never auto-creates a row
that a user may have intentionally removed. Its output is an audit proposal,
not an instruction to enable an indicator without user approval.
"""
from __future__ import annotations

from typing import Any, Mapping, Sequence

# Labels match the registered indicator options already supported by
# page_presentation.py; filters are the existing My Work provider keys.
WORK_INDICATORS = (
    ('All Open Work', 'all', None),
    ('Overdue Work', 'overdue', 'my_work_show_overdue'),
    ('Pending Approvals', 'workflow', 'my_work_show_workflow'),
    ('Assigned Tasks', 'todo', 'my_work_show_tasks'),
    ('Shared With Me', 'shared_review', 'my_work_show_tasks'),
    ('Mentions Awaiting My Response', 'mentioned_review', 'my_work_show_tasks'),
    ('Under My Responsibility', 'current_responsibility', 'my_work_show_current_user_documents'),
    ('Other Workflow Responsibilities', 'workflow_current_user', 'my_work_show_current_user_documents'),
    ('My Draft Documents', 'owned_workflow_drafts', 'my_work_show_owned_drafts'),
    ('Evaluation Assignments', 'evaluation_assignments', 'my_work_show_tasks'),
    ('Budget Alerts', 'budget_alerts', 'my_work_show_alerts'),
    ('Project Activities', 'project_activities', 'my_work_show_tasks'),
    ('Project Deliverables', 'project_deliverables', 'my_work_show_tasks'),
)


def reconcile_my_work(rows: Sequence[Mapping[str, Any]], switches: Mapping[str, Any] | None = None) -> dict[str, Any]:
    """Report coverage and ambiguity without changing saved configuration.

    Disabled rows count as explicit user configuration: they are never
    recommended for automatic restoration. Missing rows are marked for human
    review only. This function does not infer the user's intent from absence.
    """
    switches = switches or {}
    by_indicator: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        name = str(row.get('registered_indicator') or '')
        if not name:
            continue
        by_indicator.setdefault(name, []).append({
            'row_id': str(row.get('name') or ''),
            'enabled': bool(row.get('enabled', 1)),
            'style': row.get('card_design') or None,
            'order': row.get('idx'),
            'conflicting_source': bool(row.get('doctype_name') or row.get('widget_definition')),
        })
    coverage = []
    for label, key, switch in WORK_INDICATORS:
        saved = by_indicator.get(label, [])
        status = ('disabled_by_setting' if switches.get(switch) is False else
                  'missing_review_only' if not saved else
                  'conflict' if any(r['conflicting_source'] for r in saved) else
                  'configured_disabled' if not any(r['enabled'] for r in saved) else
                  'configured_enabled')
        coverage.append({'indicator': label, 'work_filter': key, 'setting': switch,
                         'status': status, 'rows': saved})
    known = {entry[0] for entry in WORK_INDICATORS}
    return {
        'page': 'my-work-center',
        'write_performed': False,
        'ready_for_native_card_retirement': (not (set(by_indicator) - known) and all(
            item['status'] in ('configured_enabled', 'configured_disabled', 'disabled_by_setting')
            for item in coverage)),
        'coverage': coverage,
        'unknown_registered_indicators': sorted(set(by_indicator) - known),
        'requires_visual_acceptance': True,
    }


def audit_my_work_settings():
    """System Manager only, read-only inspection of saved page configuration."""
    import frappe
    if 'System Manager' not in frappe.get_roles(frappe.session.user):
        frappe.throw('System Manager role is required for page content audit.', frappe.PermissionError)
    doc = frappe.get_cached_doc('Experience Settings')
    rows = [row.as_dict() for row in (doc.get('my_work_page_metrics') or [])]
    from qorg.qorg.experience.page_configuration import effective_page_settings
    settings = effective_page_settings('my-work-center')
    return reconcile_my_work(rows, settings)
