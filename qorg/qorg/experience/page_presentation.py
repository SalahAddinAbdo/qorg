"""Page-specific actions and metrics using existing child DocTypes.

This is a backend contract only; it does not replace any existing page UI.
Configured rows are the primary content source; legacy mode values remain readable.
"""
from __future__ import annotations

import frappe
from qorg.qorg.experience.workspace_presentation import _allowed, build_metric_rows, _filters
from qorg.qorg.experience.page_access import validate_company
from qorg.qorg.experience.page_configuration import effective_page_settings

SECTIONS = {
    'executive': ('Header','Quick Actions','KPI Cards','Widget Metric Cards','Needs Attention','Analytics','Workload','Data Views'),
    'my_work': ('Header','Quick Actions','KPI Cards','Widget Metric Cards','Responsibilities','Needs Attention','Review Requests','More Work Categories','Recent Activity','Additional Work Views','Data Views'),
    'preview': ('Header','Quick Actions','KPI Cards','Effective Modules','Workspace Availability','Page Configuration','Widget Definitions','Attention Providers','Validation','Safe Fallback'),
}

PAGES = {'executive-brief': 'executive', 'my-work-center': 'my_work', 'experience-preview': 'preview'}


def validate_page_rows(doc):
    for prefix in PAGES.values():
        if prefix != 'preview':
            field = f'{prefix}_page_sections'
            keys = [row.get('section_key') for row in doc.get(field) or []]
            # Legacy rows were previously ignored. Do not block migrate or
            # unrelated setting changes because of stale legacy selections.
            old = doc.get_doc_before_save() if hasattr(doc, 'get_doc_before_save') else None
            old_keys = [row.get('section_key') for row in old.get(field) or []] if old else []
            if keys != old_keys and (len(keys) != len(set(keys)) or any(key not in SECTIONS[prefix] for key in keys)):
                frappe.throw('Page section must be unique and supported on the selected page.')
        # The legacy metric-mode values are storage-compatible but no longer
        # affect rendering. Action modes are independent and remain editable.
        mode = doc.get(f'{prefix}_page_actions_mode') or 'Extend Defaults'
        if mode not in ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide'):
            frappe.throw('Invalid page content mode.')
        for row in doc.get(f'{prefix}_page_metrics') or []:
            if row.get('direct_aggregate') == 'Sum':
                if row.get('widget_definition') or row.get('registered_indicator') or not row.get('doctype_name'):
                    frappe.throw('Direct Sum requires one DocType without a linked Widget or registered indicator.')
                meta = frappe.get_meta(row.get('doctype_name'))
                df = meta.get_field(row.get('direct_value_field')) if row.get('direct_value_field') else None
                if not df or df.fieldtype not in ('Int', 'Float', 'Currency', 'Percent'):
                    frappe.throw('Direct Sum requires a valid numeric field.')
            elif row.get('direct_aggregate') not in (None, '', 'Count'):
                frappe.throw('Unsupported direct metric calculation.')
            if row.get('card_design') not in (None, '', 'Standard Card', 'Summary Card'):
                frappe.throw('Invalid page metric card design.')
            if row.get('registered_indicator'):
                work_names = ('All Open Work', 'Overdue Work', 'Pending Approvals',
                    'Assigned Tasks', 'Shared With Me', 'Mentions Awaiting My Response', 'Under My Responsibility', 'Other Workflow Responsibilities',
                    'My Draft Documents', 'Evaluation Assignments', 'Budget Alerts',
                    'Project Activities', 'Project Deliverables')
                executive_names = ('Active Projects', 'Open Purchase Orders',
                    'Outstanding Sales Invoices', 'Open Asset Incidents',
                    'Pending Travel Settlements', 'Open Training Follow-ups')
                valid = (prefix == 'my_work' and row.get('registered_indicator') in work_names or
                         prefix == 'executive' and row.get('registered_indicator') in executive_names)
                if not valid:
                    frappe.throw('Registered indicator is not supported on this page.')
                if (row.get('widget_definition') or row.get('doctype_name') or
                        row.get('only_my_records') or any(row.get(f'filter_{i}_field') for i in (1, 2))):
                    frappe.throw('Registered indicators cannot select another source, owner restriction, or extra filters.')
            if not row.get('enabled') or not row.get('widget_definition'):
                continue
            widget_name = row.get('widget_definition')
            if not frappe.db.exists('Widget Definition', widget_name):
                frappe.throw('Selected Widget Definition does not exist.')
            widget = frappe.db.get_value('Widget Definition', widget_name,
                ['widget_key', 'widget_type', 'metric_source_doctype', 'provider_method', 'data_source_type', 'data_aggregate', 'data_value_field', 'data_group_field', 'item_limit', 'data_report', 'data_allow_empty_report_filters', 'multi_source_json', 'enabled', 'surfaces'], as_dict=True)
            from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
            supported = {d['key']: d['doctype'] for d in KPI_DEFINITIONS}
            valid_source = (widget and (
                (widget.get('data_source_type') == 'Multiple DocTypes'
                 and widget.widget_type == 'Metric'
                 and widget.provider_method == 'qorg.qorg.experience.widget_multi_sources.get_multi_metric') or
                (widget.get('data_source_type') == 'DocType' and (
                    (widget.widget_type in ('Metric', 'Chart', 'Table')
                     and widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_metric') or
                    (widget.widget_type == 'List'
                     and widget.provider_method == 'qorg.qorg.experience.widget_record_list.get_record_list'))) or
                (widget.get('data_source_type') == 'Report' and widget.widget_type == 'Metric'
                 and widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_report_metric') or
                (widget.get('data_source_type') in (None, '', 'Registered Provider') and widget.widget_type == 'Metric'
                 and supported.get(widget.widget_key) == widget.metric_source_doctype)))
            if not widget or not widget.enabled or not valid_source:
                frappe.throw('Select an enabled registered KPI Metric Widget Definition.')
            # Existing mismatched rows remain editable/disableable; reject a new
            # incompatible selection instead of silently hiding it at runtime.
            surfaces = {value.strip() for value in (widget.get('surfaces') or '').split(',') if value.strip()}
            page = next(name for name, key in PAGES.items() if key == prefix)
            old = doc.get_doc_before_save() if hasattr(doc, 'get_doc_before_save') else None
            previous = next((r for r in old.get(f'{prefix}_page_metrics') or [] if r.name == row.name), None) if old else None
            if (surfaces and page not in surfaces and not getattr(frappe.flags, 'in_migrate', False)
                    and not (previous and previous.get('widget_definition') == widget_name)):
                frappe.throw('Widget Definition is not enabled for the selected page surface.')
            placement = row.get('display_placement') or 'Automatic'
            if placement not in ('Automatic', 'After Metrics', 'Before Main Content', 'After Main Content'):
                frappe.throw('Unsupported page widget placement.')
            if widget.widget_type == 'Metric' and placement != 'Automatic':
                frappe.throw('Metric cards use fixed upper and lower rows; placement applies only to Chart and Table.')
            if widget.get('data_source_type') not in ('Report', 'Multiple DocTypes') and row.get('doctype_name') and row.get('doctype_name') != widget.metric_source_doctype:
                frappe.throw('Card DocType must match the linked Widget Definition source.')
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


def configured_sections(doc, prefix):
    """Only stored, supported rows override placement and visibility.
    Unlisted sections retain their normal layout; preview stays unchanged.
    """
    if prefix == 'preview':
        return []
    result, seen = [], set()
    for index, row in enumerate(doc.get(f'{prefix}_page_sections') or []):
        key = row.get('section_key')
        if key not in SECTIONS[prefix] or key in seen:
            continue
        seen.add(key)
        result.append({'key': key, 'enabled': bool(row.get('enabled')),
                       'sequence': int(row.get('sequence') or 0), 'index': index})
    return sorted(result, key=lambda row: (row['sequence'], row['index']))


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


def build_page_presentation(page, company=None, *, work_data=None):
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
    from qorg.qorg.experience.page_modes import CONFIGURED_METRIC_MODE, visibility
    action_mode = visibility(doc.get(f'{prefix}_page_actions_mode'))
    actions = ([item for row in ((doc.get(f'{prefix}_page_actions') or []) if action_mode['configured'] else [])
                if (item := _action(row)) is not None])
    metric_mode = visibility(CONFIGURED_METRIC_MODE)
    configured_metrics_visible = metric_mode['configured']
    rows = (doc.get(f'{prefix}_page_metrics') or []) if configured_metrics_visible else []
    omitted = []
    # Frappe get_list applies document-level permissions. Do not require a
    # Company field or silently force owner scope: both are opt-in filters.
    # A selected company is page context, not an implicit filter for every DocType.
    # Explicit company/owner filters from the configured metric remain intact.
    # Direct cards retain their existing filters and permission-aware counting.
    # Linked cards reuse only the approved Executive KPI provider; arbitrary
    # Widget Definition provider_method values are never executed here.
    # Registered work indicators reuse existing provider counts and do not
    # query an unrelated DocType or expose unrestricted List routes.
    WORK_KEYS = {
        'All Open Work': 'all', 'Overdue Work': 'overdue',
        'Pending Approvals': 'workflow', 'Assigned Tasks': 'todo',
        'Shared With Me': 'shared_review', 'Mentions Awaiting My Response': 'mentioned_review',
        'Under My Responsibility': 'current_responsibility',
        'Other Workflow Responsibilities': 'workflow_current_user',
        'My Draft Documents': 'owned_workflow_drafts',
        'Evaluation Assignments': 'evaluation_assignments',
        'Budget Alerts': 'budget_alerts', 'Project Activities': 'project_activities',
        'Project Deliverables': 'project_deliverables',
    }
    # Reuse identical registered KPI calculations within the current request.
    # Different companies or card-level filters still calculate separately.
    kpi_counts = {}
    def registered_count(definition, scope_company):
        from qorg.qorg.experience.executive_brief import _count
        key = (definition['label'], scope_company)
        if key not in kpi_counts:
            kpi_counts[key] = _count(definition, scope_company, user=frappe.session.user)
        return kpi_counts[key]

    registered_cards = []
    if (page == 'my-work-center' and configured_metrics_visible and
            any(row.get('enabled') and row.get('registered_indicator') for row in rows)):
        from qorg.qorg.experience.my_work import build_my_work
        # Use exactly the same permission-filtered service as the page.
        work = work_data if work_data is not None else build_my_work(company=company, user=frappe.session.user, limit=50)
        counts = work.get('provider_counts') or {}
        switches_for_work = work.get('settings') or {}
        visibility = {
            'workflow': 'my_work_show_workflow', 'todo': 'my_work_show_tasks',
            'shared_review': 'my_work_show_tasks', 'mentioned_review': 'my_work_show_tasks',
            'current_responsibility': 'my_work_show_current_user_documents',
            'workflow_current_user': 'my_work_show_current_user_documents',
            'owned_workflow_drafts': 'my_work_show_owned_drafts',
            'evaluation_assignments': 'my_work_show_tasks',
            'budget_alerts': 'my_work_show_alerts',
            'project_activities': 'my_work_show_tasks',
            'project_deliverables': 'my_work_show_tasks',
            'overdue': 'my_work_show_overdue',
        }
        for row in rows:
            key = WORK_KEYS.get(row.get('registered_indicator'))
            if not key or not row.get('enabled'):
                continue
            if row.get('widget_definition') or row.get('doctype_name'):
                continue  # Ambiguous source: validation rejects this on save.
            setting = visibility.get(key)
            if setting and not switches_for_work.get(setting, True):
                continue
            # Registered cards use the same scoped work provider counts.
            count = (work.get('total', 0) if key == 'all' else
                     (work.get('counts') or {}).get('overdue', 0) if key == 'overdue' else
                     counts.get(key, 0))
            registered_cards.append({'row_id': row.get('name'), 'label': row.get('label'), 'icon': row.get('icon'),
                'value': int(count or 0), 'work_filter': key,
                'click_action': 'Filter My Work', 'registered_indicator': row.get('registered_indicator')})
    if page == 'executive-brief' and configured_metrics_visible:
        from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
        executive_definitions = {d['label']: d for d in KPI_DEFINITIONS}
        for row in rows:
            name = row.get('registered_indicator')
            definition = executive_definitions.get(name)
            if not definition or not row.get('enabled'):
                continue
            if row.get('widget_definition') or row.get('doctype_name'):
                continue
            # Use the registered company-scoped KPI only for a selected row.
            metric = registered_count(definition, company)
            if metric:
                registered_cards.append({
                    'row_id': row.get('name'), 'label': row.get('label') or definition['label'],
                    'icon': row.get('icon'), 'description': row.get('description') or definition['definition'],
                    'value': metric['value'], 'doctype': definition['doctype'],
                    'filters': metric.get('filters') or {},
                    'click_action': 'Open Filtered List',
                    'registered_indicator': name,
                })
    rows = [r for r in rows if not r.get('registered_indicator')]
    # Each enabled settings row is intentional. Do not silently drop a second
    # occurrence of a Widget Definition: it may have different presentation,
    # position, label or interaction on the same page.
    direct_rows = [r for r in rows if not r.get('widget_definition')]
    linked_rows = [r for r in rows if r.get('widget_definition') and r.get('enabled')]
    scope = "personal" if page == "my-work-center" else None
    metrics = (build_metric_rows(direct_rows, limit=len(direct_rows), scope=scope, company=company)
               if scope else build_metric_rows(direct_rows, limit=len(direct_rows)))
    widget_cards = []
    content_widgets = []
    if linked_rows:
        from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
        definitions = {d['key']: d for d in KPI_DEFINITIONS}
        for row in linked_rows:
            name = row.get('widget_definition')
            if not frappe.db.exists('Widget Definition', name):
                omitted.append({'label': row.get('label'), 'reason': 'Widget Definition does not exist'})
                continue
            widget = frappe.get_doc('Widget Definition', name)
            from qorg.qorg.experience.widget_registry import definition_visible
            if not definition_visible(widget, surface=page, company=company):
                omitted.append({'label': row.get('label'), 'reason': 'Widget is unavailable for this page or current permissions'})
                continue
            if (widget and widget.enabled and widget.widget_type == 'Metric'
                    and widget.get('data_source_type') == 'Multiple DocTypes'
                    and widget.provider_method == 'qorg.qorg.experience.widget_multi_sources.get_multi_metric'):
                # A composite count cannot open one arbitrary DocType list.
                # Row-level filters and owner restrictions are unsupported here;
                # every constituent source must define its own validated filters.
                if (row.get('doctype_name') or row.get('only_my_records') or
                        any(row.get(f'filter_{i}_field') for i in (1, 2))):
                    omitted.append({'label': row.get('label'), 'reason': 'Multi-source rows must configure filters inside Widget Definition'})
                    continue
                from qorg.qorg.experience.widget_multi_sources import get_multi_metric
                try:
                    result = get_multi_metric(widget, scope=scope, company=company)
                except Exception:
                    frappe.log_error(title='Multi-source widget unavailable', message=frappe.get_traceback())
                    result = None
                if result is None:
                    omitted.append({'label': row.get('label'), 'reason': 'Multi-source metric is unavailable'})
                    continue
                widget_cards.append({'row_id': row.get('name'), 'label': row.get('label') or name,
                    'icon': row.get('icon'), 'description': row.get('description') or '',
                    'value': result['value'], 'breakdown': result['breakdown'],
                    'click_action': 'Open Breakdown', 'widget_definition': name})
                continue
            if (widget and widget.enabled and widget.widget_type == 'List'
                    and widget.get('data_source_type') == 'DocType'
                    and widget.provider_method == 'qorg.qorg.experience.widget_record_list.get_record_list'):
                from qorg.qorg.experience.widget_record_list import get_record_list
                try:
                    source = widget.get('metric_source_doctype')
                    if row.get('doctype_name') and row.get('doctype_name') != source:
                        raise ValueError('Record List source mismatch')
                    filter_row = frappe._dict(row.as_dict())
                    filter_row.doctype_name = source
                    filters = _filters(filter_row)
                    if row.get('only_my_records'):
                        if 'owner' in filters and filters['owner'] not in (frappe.session.user, ['=', frappe.session.user]):
                            raise ValueError('Conflicting owner filter')
                        filters['owner'] = ['=', frappe.session.user]
                    result = get_record_list(widget, filters, scope=scope, company=company)
                    if result:
                        content_widgets.append({'row_id': row.get('name'), 'label': row.get('label') or widget.label,
                            'description': row.get('description') or '', 'kind': 'list', 'rows': result['rows'],
                            'total': result['total'], 'item_limit': result.get('item_limit', 5),
                            'display_style': result.get('display_style', 'List'),
                            'show_empty_state': result.get('show_empty_state', True),
                            'show_item_count': result.get('show_item_count', True),
                            'show_item_actions': result.get('show_item_actions', True),
                            'list_source': {'doctype': result['doctype'], 'filters': result['filters']}
                            if widget.get('record_action_type') != 'No Action' and result.get('show_item_actions', True) else None,
                            'placement': row.get('display_placement') or 'Automatic',
                            'display_width': row.get('display_width') or 'Half Width'})
                except Exception:
                    omitted.append({'label': row.get('label'), 'reason': 'Record List source unavailable'})
                continue
            if widget and widget.enabled and widget.widget_type in ('Chart', 'Table') and widget.get('data_source_type') == 'DocType' and widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_metric':
                from qorg.qorg.experience.widget_data_sources import get_grouped_data
                try:
                    source = widget.metric_source_doctype
                    if row.get('doctype_name') and row.get('doctype_name') != source:
                        raise ValueError('Source mismatch')
                    filter_row = frappe._dict(row.as_dict())
                    filter_row.doctype_name = source
                    filters = _filters(filter_row)
                    if row.get('only_my_records'):
                        if 'owner' in filters and filters['owner'] not in (frappe.session.user, ['=', frappe.session.user]):
                            raise ValueError('Conflicting owner filter')
                        filters['owner'] = ['=', frappe.session.user]
                    result = get_grouped_data(widget, filters, scope=scope, company=company)
                    if result:
                        content_widgets.append({'row_id': row.get('name'), 'label': row.get('label'), 'description': row.get('description') or '',
                            'kind': result['kind'], 'rows': result['rows'], 'total': result['total'], 'omitted_count': result.get('omitted_count', 0),
                            'chart_type': widget.get('chart_type') or 'Bar',
                            'chart_palette': widget.get('chart_palette') or 'Theme',
                            'chart_colors': [c for c in (widget.get('chart_color_1'), widget.get('chart_color_2'), widget.get('chart_color_3')) if isinstance(c, str) and __import__('re').fullmatch(r'#[0-9A-Fa-f]{6}', c)],
                            'placement': row.get('display_placement') or 'Automatic',
                            'display_width': 'Full Width' if row.get('display_width') == 'Full Width' else 'Half Width',
                            # Only offer drilldown for an exact, representable group filter.
                            'drilldown': ({'doctype': source, 'group_field': result['group_field'],
                                           'filters': result['filters']} if
                                          result['group_field'] != 'docstatus' and frappe.get_meta(source).get_field(result['group_field']).fieldtype
                                          in ('Select', 'Link', 'Data') and result['group_field'] not in result['filters']
                                          else None)})
                except Exception:
                    omitted.append({'label': row.get('label'), 'reason': 'Chart or table source unavailable'})
                continue
            if widget and widget.enabled and widget.widget_type == 'Metric' and widget.get('data_source_type') == 'DocType' and widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_metric':
                from qorg.qorg.experience.widget_data_sources import get_metric
                try:
                    source = widget.metric_source_doctype
                    if row.get('doctype_name') and row.get('doctype_name') != source:
                        raise ValueError('Card source mismatch')
                    filter_row = frappe._dict(row.as_dict())
                    filter_row.doctype_name = source
                    filters = _filters(filter_row)
                    if row.get('only_my_records'):
                        if 'owner' in filters and filters['owner'] not in (frappe.session.user, ['=', frappe.session.user]):
                            raise ValueError('Conflicting owner filter')
                        filters['owner'] = ['=', frappe.session.user]
                    result = get_metric(widget, filters, scope=scope, company=company)
                    if result is None:
                        continue
                    widget_cards.append({'row_id': row.get('name'), 'label': row.get('label'), 'icon': row.get('icon'),
                        'description': row.get('description') or '', 'value': result['value'],
                        'doctype': source, 'filters': result['filters'], 'click_action': 'Open Filtered List',
                        'widget_definition': name})
                except Exception:
                    omitted.append({'label': row.get('label'), 'reason': 'Invalid or unavailable widget source'})
                continue
            if widget and widget.enabled and widget.widget_type == 'Metric' and widget.get('data_source_type') == 'Report' and widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_report_metric':
                if scope == 'personal':
                    omitted.append({'label': row.get('label'), 'reason': 'Report cannot guarantee personal work scope'})
                    continue
                from qorg.qorg.experience.widget_data_sources import get_report_metric
                # Report filters cannot be silently mapped to card DocType filters.
                if any(row.get(f'filter_{i}_field') for i in (1, 2)) or row.get('only_my_records'):
                    omitted.append({'label': row.get('label'), 'reason': 'Report metrics do not support card record filters'})
                    continue
                try:
                    report_value = get_report_metric(widget)
                except Exception:
                    report_value = None
                if report_value:
                    widget_cards.append({'row_id': row.get('name'), 'label': row.get('label'), 'icon': row.get('icon'),
                        'description': row.get('description') or '', 'value': report_value['value'],
                        'doctype': report_value['doctype'], 'filters': report_value['filters'],
                        'click_action': 'Open Report', 'click_reference': report_value['report'],
                        'report_filters': report_value['filters'],
                        'widget_definition': name})
                continue
            if scope == 'personal':
                continue  # Organization-wide registered KPI is not a personal work queue.
            definition = definitions.get(widget.widget_key) if widget and widget.enabled and widget.widget_type == 'Metric' else None
            # A saved row is intentional even when it reuses the same provider.
            # No native-display deduplication is allowed here.
            if not definition or widget.metric_source_doctype != definition['doctype']:
                omitted.append({'label': row.get('label'), 'reason': 'Unsupported or disabled widget definition'})
                continue
            if row.get('doctype_name') and row.get('doctype_name') != definition['doctype']:
                omitted.append({'label': row.get('label'), 'reason': 'Widget source and card DocType differ'})
                continue
            result = registered_count(definition, None)
            if not result:
                continue  # No visible card or diagnostic when source permissions deny access.
            # Apply the card's existing filters as additional constraints. Never
            # ignore a configured filter or override the registered KPI filters.
            try:
                # The shared validator needs a DocType, which linked rows may omit.
                filter_row = frappe._dict(row.as_dict())
                filter_row.doctype_name = definition['doctype']
                extra = _filters(filter_row)
                combined = dict(result.get('filters') or {})
                if set(extra).intersection(combined):
                    raise ValueError('Conflicting widget and card filters')
                combined.update(extra)
                if row.get('only_my_records'):
                    if 'owner' in combined:
                        raise ValueError('Conflicting owner filter')
                    combined['owner'] = ['=', frappe.session.user]
                if combined == (result.get('filters') or {}):
                    value = result['value']
                else:
                    counted = frappe.get_list(definition['doctype'], filters=combined,
                        fields=[{'COUNT': 'name', 'as': 'value'}], limit_page_length=1)
                    value = int((counted[0].get('value') if counted else 0) or 0)
            except Exception:
                omitted.append({'label': row.get('label'), 'reason': 'Widget card filters are invalid or unavailable'})
                continue
            widget_cards.append({'row_id': row.get('name'), 'label': row.get('label') or result['label'],
                'icon': row.get('icon'), 'description': row.get('description') or '',
                'value': value, 'doctype': definition['doctype'],
                'filters': combined, 'click_action': 'Open Filtered List',
                'widget_definition': name})
    cards = []
    for row in metrics:
        # Fail closed: no clickable destination on unavailable values.
        action = row.get('click_action')
        if row.get('unavailable'):
            action = 'No Action'
        elif row.get('direct_aggregate') == 'Sum' and action == 'Open Filtered List':
            # The list shows contributing records, not a count equal to the sum.
            action = 'Open Filtered List'
        elif action == 'Open Report':
            if row.get('filters'):
                action = 'No Action'
            target = row.get('report')
            if action == 'No Action' or not target or not frappe.db.exists('Report', target):
                action = 'No Action'
            else:
                from qorg.qorg.design_system.api import _get_permitted_report
                if not _get_permitted_report(target):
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
        cards.append({'row_id': row.get('name'), 'label': row.get('label'), 'icon': row.get('icon'),
                      'value': row.get('value'), 'unavailable': bool(row.get('unavailable')),
                      'doctype': row.get('doctype_name'),
                      'filters': row.get('filters') if not row.get('unavailable') else {},
                      'click_action': action, 'click_reference': (row.get('click_reference') if action != 'No Action' else None),
                      'light_colors': row.get('light_colors'), 'dark_colors': row.get('dark_colors')})
    sections = configured_sections(doc, prefix)
    theme = frappe.get_cached_doc('Design System Settings')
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
    action_choice = doc.get(f'{prefix}_page_actions_mode') or 'Extend Defaults'
    modes = {
        'actions': action_choice if action_choice in ('Extend Defaults', 'Defaults Only', 'Configured Only', 'Hide') else 'Extend Defaults',
        'metrics': CONFIGURED_METRIC_MODE,
    }
    # Phase 3: a single page-ordered presentation contract. Preserve legacy
    # response keys for existing consumers until the visual acceptance gate.
    by_row = {}
    for card in cards + registered_cards + widget_cards:
        if card.get('row_id'):
            by_row[card['row_id']] = ('Metric', card)
    for widget in content_widgets:
        if widget.get('row_id'):
            by_row[widget['row_id']] = (widget.get('kind', '').title(), widget)
    page_items = []
    for row in doc.get(f'{prefix}_page_metrics') or []:
        if not row.get('enabled') or row.name not in by_row:
            continue
        kind, item = by_row[row.name]
        page_items.append({**item, 'content_type': kind,
            'card_design': (row.get('card_design') or
                ('Summary Card' if row.get('widget_definition') and kind == 'Metric' else 'Standard Card'))
                if kind == 'Metric' else None,
            'order': row.idx or 0})
    # No native fallback even for empty, disabled or unavailable metric rows.
    # Work providers, responsibilities, attention lists and action modes remain.
    my_work_cards_managed = page == 'my-work-center'
    return {'page_card_columns': max(1, min(4, int(switches.get('page_card_columns') or 4))), 'my_work_cards_managed': my_work_cards_managed, 'page_items': page_items, 'actions': actions, 'metrics': cards + registered_cards, 'widget_metrics': widget_cards, 'content_widgets': content_widgets, 'metric_diagnostics': omitted, 'scope_notice': ('Metrics use document permissions and configured filters; the selected company is not automatically applied. ' if company else '') + ('Work counts reflect all matching assigned, open records; lists show a preview.' if page == 'my-work-center' and registered_cards else ''), 'mode': 'extend', 'modes': modes,
            'visual': visual, 'sections': sections, 'company': company}


def attach_page_presentation(data, page):
    """Compose the display in the same request, retaining the base page on failure.

    Only server-built data is accepted here; the public presentation API does
    not accept externally supplied counts. No cross-request/user cache.
    """
    if not data.get('disabled'):
        try:
            data['presentation'] = build_page_presentation(
                page, company=data.get('company'),
                work_data=data if page == 'my-work-center' else None)
        except Exception:
            frappe.log_error(title='Page presentation unavailable', message=frappe.get_traceback())
    return data


@frappe.whitelist()
def get_page_presentation(page, company=None):
    return build_page_presentation(page, company=company)


@frappe.whitelist()
def get_page_metric_breakdown(page, row_id, company=None):
    """Current-user breakdown: resolve from saved settings, never client filters."""
    from qorg.qorg.experience.widget_multi_sources import get_page_breakdown
    return get_page_breakdown(page, row_id, company=company)
