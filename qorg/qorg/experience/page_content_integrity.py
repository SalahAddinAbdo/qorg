"""Read-only audit of page-content payloads and navigation contracts.

Pure checks are reusable in unit tests; live checks are opt-in and run under
current Frappe permissions. No SQL, writes, or privileged bypasses.
"""
from __future__ import annotations
from typing import Any, Mapping, Sequence

VALID_STYLES = frozenset({'Standard Card', 'Summary Card'})
VALID_TYPES = frozenset({'Metric', 'Chart', 'Table'})


def audit_payload(items: Sequence[Mapping[str, Any]]) -> list[dict[str, Any]]:
    issues: list[dict[str, Any]] = []
    seen: set[str] = set()
    previous_order = -1
    for index, item in enumerate(items):
        ident = str(item.get('row_id') or '')
        label = str(item.get('label') or '')
        def issue(code: str):
            issues.append({'index': index, 'row_id': ident, 'label': label, 'code': code})
        if not ident:
            issue('missing_row_identity')
        elif ident in seen:
            issue('duplicate_row_identity')
        seen.add(ident)
        try:
            order = int(item.get('order'))
        except (ValueError, TypeError, OverflowError):
            issue('invalid_row_order')
            order = previous_order
        if order < previous_order:
            issue('out_of_order')
        previous_order = order
        kind = item.get('content_type')
        if kind not in VALID_TYPES:
            issue('unsupported_content_type')
        if kind == 'Metric':
            if item.get('card_design') not in VALID_STYLES:
                issue('invalid_card_design')
            value = item.get('value')
            if not item.get('unavailable') and (value is None or isinstance(value, bool)):
                issue('missing_metric_value')
            action = item.get('click_action') or 'No Action'
            if action == 'Open Filtered List':
                if not item.get('doctype') or not isinstance(item.get('filters'), dict):
                    issue('list_navigation_missing_effective_filters')
            elif action == 'Open Report':
                if not item.get('click_reference'):
                    issue('report_navigation_missing_reference')
            elif action == 'Open Workspace':
                if not item.get('click_reference'):
                    issue('workspace_navigation_missing_reference')
            elif action == 'Filter My Work':
                if not item.get('work_filter'):
                    issue('work_filter_missing_key')
            elif action != 'No Action':
                issue('unsupported_metric_action')
        elif kind in ('Chart', 'Table'):
            if item.get('card_design'):
                issue('visualization_has_card_style')
            if not isinstance(item.get('rows'), list):
                issue('visualization_rows_unavailable')
    return issues


def audit_page(page: str, company: str | None = None, *, check_counts: bool = False) -> dict[str, Any]:
    """Audit a real page under current session permissions, never as Administrator.

    Count parity is optional: it reruns the same permission-filtered Frappe
    count query, but is not a browser List-view acceptance substitute.
    """
    import frappe
    from qorg.qorg.experience.page_presentation import build_page_presentation
    if 'System Manager' not in frappe.get_roles(frappe.session.user):
        frappe.throw('System Manager role is required for page content audit.', frappe.PermissionError)
    payload = build_page_presentation(page, company=company)
    items = payload.get('page_items') or []
    issues = audit_payload(items)
    if check_counts:
        for index, item in enumerate(items):
            if item.get('content_type') != 'Metric' or item.get('unavailable'):
                continue
            if item.get('click_action') != 'Open Filtered List':
                continue
            doctype, filters = item.get('doctype'), item.get('filters')
            if not doctype or not isinstance(filters, dict):
                continue
            try:
                rows = frappe.get_list(doctype, filters=filters,
                    fields=[{'COUNT': 'name', 'as': 'value'}], limit_page_length=1)
                actual = int((rows[0].get('value') if rows else 0) or 0)
                if actual != int(item.get('value')):
                    issues.append({'index': index, 'row_id': item.get('row_id'),
                        'label': item.get('label'), 'code': 'count_vs_list_query_mismatch',
                        'card_value': item.get('value'), 'list_query_value': actual})
            except Exception:
                issues.append({'index': index, 'row_id': item.get('row_id'),
                    'label': item.get('label'), 'code': 'count_parity_query_unavailable'})
    return {'page': page, 'company': payload.get('company'), 'checked_items': len(items),
            'issues': issues, 'passed': not issues, 'writes_performed': False,
            'browser_acceptance_performed': False}
