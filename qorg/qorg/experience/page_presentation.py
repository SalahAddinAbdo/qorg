"""Page-specific actions and metrics using existing child DocTypes.

This is a backend contract only; it does not replace any existing page UI.
Configured entries EXTEND built-in content, rather than replacing it.
"""
from __future__ import annotations

import frappe
from qorg.qorg.experience.workspace_presentation import _allowed, build_metric_rows
from qorg.qorg.experience.page_access import validate_company
from qorg.qorg.experience.page_configuration import effective_page_settings

SECTIONS = {
    'executive': ('Header','Quick Actions','KPI Cards','Needs Attention','Analytics'),
    'my_work': ('Header','Quick Actions','KPI Cards','Responsibilities','Needs Attention','More Work Categories','Recent Activity','Additional Work Views'),
    'preview': ('Header','Quick Actions','KPI Cards','Effective Modules','Workspace Availability','Page Configuration','Widget Definitions','Attention Providers','Validation','Safe Fallback'),
}

PAGES = {'executive-brief': 'executive', 'my-work-center': 'my_work', 'experience-preview': 'preview'}


def validate_page_rows(doc):
    for prefix in PAGES.values():
        # Section ordering is retired. Keep legacy child rows in metadata for
        # migration compatibility, but do not validate or apply them.
        for kind in ('actions', 'metrics'):
            mode = doc.get(f'{prefix}_page_{kind}_mode') or 'Extend Defaults'
            if mode not in ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide'):
                frappe.throw('Invalid page content mode.')
            rows = doc.get(f'{prefix}_page_{kind}') or []
            if len(rows) > 12:
                frappe.throw('A page supports at most 12 configured actions or metric cards.')
        for row in doc.get(f'{prefix}_page_actions') or []:
            if not row.get('enabled'):
                continue
            if not (row.get('label') or '').strip() or row.get('action_type') == 'Advanced Route':
                frappe.throw('A quick action requires a label and a supported destination.')
            field = {'New Document': 'document_type', 'Open List': 'document_type',
                     'Open Report': 'report', 'Open Page': 'page',
                     'Open Workspace': 'workspace'}.get(row.get('action_type'))
            if not field or not row.get(field):
                frappe.throw('A quick action requires a valid destination.')


def _action(row):
    if not row.get('enabled') or not _allowed(row):
        return None
    target = {'New Document': row.get('document_type'), 'Open List': row.get('document_type'),
              'Open Report': row.get('report'), 'Open Page': row.get('page'),
              'Open Workspace': row.get('workspace')}.get(row.get('action_type'))
    if not target:
        return None
    return {'label': row.get('label'), 'icon': row.get('icon'),
            'action_type': row.get('action_type'), 'target': target, 'style': row.get('style')}


def build_page_presentation(page, company=None):
    if frappe.session.user == 'Guest':
        frappe.throw('Sign in required', frappe.PermissionError)
    if page not in PAGES:
        frappe.throw('Unsupported page', frappe.ValidationError)
    switches = effective_page_settings(page)
    enable_field = {'executive-brief': 'enable_executive_brief',
                    'my-work-center': 'enable_my_work',
                    'experience-preview': 'enable_experience_preview'}[page]
    if not switches.get(enable_field, False):
        frappe.throw('Page is disabled', frappe.PermissionError)
    if page == 'experience-preview' and 'System Manager' not in frappe.get_roles(frappe.session.user):
        frappe.throw('Preview requires an administrator', frappe.PermissionError)
    company = validate_company(company, frappe.session.user)
    prefix = PAGES[page]
    doc = frappe.get_cached_doc('Experience Settings')
    show_actions = switches.get('executive_show_actions', True) if page == 'executive-brief' else True
    actions = ([item for row in (doc.get(f'{prefix}_page_actions') or [])
                if (item := _action(row)) is not None] if show_actions else [])
    rows = doc.get(f'{prefix}_page_metrics') or []
    omitted = []
    # Frappe get_list applies document-level permissions. Do not require a
    # Company field or silently force owner scope: both are opt-in filters.
    # A selected company is page context, not an implicit filter for every DocType.
    # Explicit company/owner filters from the configured metric remain intact.
    metrics = build_metric_rows(rows, limit=12)
    cards = []
    for row in metrics:
        # Fail closed: no clickable destination on unavailable values.
        action = row.get('click_action')
        if row.get('unavailable'):
            action = 'No Action'
        elif action == 'Open Report':
            if row.get('filters'):
                action = 'No Action'
            target = row.get('report')
            if action == 'No Action' or not target or not frappe.db.exists('Report', target):
                action = 'No Action'
            else:
                report = frappe.get_doc('Report', target)
                if not (report.ref_doctype and frappe.has_permission(report.ref_doctype, 'read')
                        and frappe.has_permission('Report', 'read', doc=report)):
                    action = 'No Action'
        elif action == 'Open Workspace':
            target = row.get('workspace')
            if not (target and frappe.db.exists('Workspace', target)
                    and frappe.has_permission('Workspace', 'read', doc=target)):
                action = 'No Action'
        elif action == 'Open Filtered List':
            if not row.get('doctype_name') or not frappe.has_permission(row.get('doctype_name'), 'read'):
                action = 'No Action'
        elif action not in ('Open Filtered List', 'Open Report', 'Open Workspace'):
            action = 'No Action'
        cards.append({'label': row.get('label'), 'icon': row.get('icon'),
                      'value': row.get('value'), 'unavailable': bool(row.get('unavailable')),
                      'doctype': row.get('doctype_name'),
                      'filters': row.get('filters') if not row.get('unavailable') else {},
                      'click_action': action, 'click_reference': (row.get('click_reference') if action != 'No Action' else None),
                      'light_colors': row.get('light_colors'), 'dark_colors': row.get('dark_colors')})
    # Page layout is owned by the page. Legacy section rows are intentionally ignored.
    sections = []
    theme = frappe.get_cached_doc('Q Org Design System Settings')
    def color(value):
        value = str(value or '')
        return value if len(value) == 7 and value.startswith('#') and all(c in '0123456789abcdefABCDEF' for c in value[1:]) else None
    def radius(value):
        try:
            return max(0, min(32, int(value)))
        except (ValueError, TypeError):
            return None
    def button_height(value):
        try:
            return max(32, min(64, int(value or 40)))
        except (TypeError, ValueError, OverflowError):
            return 40
    visual = {'primary': color(theme.get('primary_color')),
              'secondary': color(theme.get('secondary_color')),
              'button_radius': radius(theme.get('desk_button_radius')),
              'button_height': button_height(theme.get('desk_button_height')),
              'card_radius': radius(theme.get('workspace_widget_radius'))}
    if not switches.get('page_use_theme', True):
        visual = {}
    modes = {}
    for kind in ('actions', 'metrics'):
        field = f'{prefix}_page_{kind}_mode'
        choice = doc.get(field) or 'Extend Defaults'
        modes[kind] = choice if choice in ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide') else 'Extend Defaults'
    if not show_actions:
        modes['actions'] = 'Hide'
    return {'actions': actions, 'metrics': cards, 'metric_diagnostics': omitted, 'scope_notice': ('Metrics use document permissions and configured filters; the selected company is not automatically applied.' if company else None), 'mode': 'extend', 'modes': modes,
            'visual': visual, 'sections': sections, 'company': company}


@frappe.whitelist()
def get_page_presentation(page, company=None):
    return build_page_presentation(page, company=company)
