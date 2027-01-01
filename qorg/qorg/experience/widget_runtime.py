"""Safe page widget bindings; never execute provider_method from configuration."""
from __future__ import annotations

import frappe
from qorg.qorg.experience.widget_registry import resolve_widgets

SUPPORTED = {
    "my-work-center": {"my_work_assignments", "attention_center"},
    "executive-brief": {"executive_metrics", "attention_center"},
}


def allowed_page_widget_keys(surface, *, user, company=None, profile=None):
    """Resolved keys after profile visibility and allowlist enforcement."""
    return [w["widget_key"] for w in resolve_widgets(surface=surface, user=user,
            company=company, profile=profile) if w["widget_key"] in SUPPORTED.get(surface, set())]


def bind_page_widgets(surface, *, user, company=None, profile=None, data=None):
    """Bind approved registry keys to already permission-filtered page data."""
    data = data or {}
    widgets = resolve_widgets(surface=surface, user=user, company=company, profile=profile)
    bound = []
    for widget in widgets:
        key = widget["widget_key"]
        if key not in SUPPORTED.get(surface, set()):
            # Unknown and unimplemented providers are never invoked.
            continue
        if key == "executive_metrics":
            values = data.get("metrics") or []
        elif key == "my_work_assignments":
            values = [item for item in (data.get("items") or [])
                      if "todo" in item.get("source_providers", [item.get("provider")])]
        else:
            values = data.get("items") or []
        limit = max(1, min(50, int(widget.get("item_limit") or 5)))
        bound.append({
            "key": key, "label": widget["label"], "type": widget["type"],
            "sequence": widget.get("sequence", 9999),
            "state": "ready" if values else "empty",
            "items": values[:limit], "count": len(values),
            "refresh": widget.get("refresh"),
            "display_style": widget.get("display_style") or "List",
            "show_empty_state": bool(widget.get("show_empty_state", True)),
            "show_item_count": bool(widget.get("show_item_count", True)),
            "show_item_actions": bool(widget.get("show_item_actions", True)),
        })
    return sorted(bound, key=lambda w: (w["sequence"], w["key"]))


@frappe.whitelist()
def preview_widget(widget_key):
    """Read-only, current-user preview of approved page widgets; no configured Python is executed."""
    from qorg.qorg.experience.widget_registry import BUILTINS
    if frappe.session.user == 'Guest':
        frappe.throw('Sign in to preview widgets', frappe.PermissionError)
    if not frappe.has_permission('Widget Definition', 'read'):
        frappe.throw('Not permitted to preview widget configuration', frappe.PermissionError)
    # Individual registered executive KPI definitions are reusable from the
    # page Metric Cards table, not standalone arbitrary Python providers.
    from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS, _count
    record_name = frappe.db.get_value('Widget Definition', {'widget_key': widget_key}, 'name')
    if record_name:
        source_widget = frappe.get_doc('Widget Definition', record_name)
        source_widget.check_permission('read')
        from qorg.qorg.experience.widget_registry import definition_visible
        if not definition_visible(source_widget):
            return {'status': 'not_visible', 'reason': 'Definition is disabled or restricted by configuration.'}
        if source_widget.get('data_source_type') == 'Registered Provider' and source_widget.get('work_provider_key'):
            from qorg.qorg.experience import attention_providers
            from qorg.qorg.experience.attention import collect_attention, get_provider_registry
            key = source_widget.get('work_provider_key')
            if key not in get_provider_registry():
                return {'status': 'unsupported', 'reason': 'Work provider is not registered.'}
            result = collect_attention({'user': frappe.session.user, 'scope': 'personal', 'complete': True}, [{'key': key, 'limit': source_widget.get('item_limit')}], limit=50)
            return {'status': 'available', 'widget_key': widget_key, 'count': result['total'], 'surface': 'my-work-center', 'placement': 'Work Content'}
        if source_widget.get('data_source_type') == 'Multiple DocTypes' and source_widget.get('provider_method') == 'qorg.qorg.experience.widget_multi_sources.get_multi_metric':
            from qorg.qorg.experience.widget_multi_sources import get_multi_metric
            try:
                result = get_multi_metric(source_widget, scope='personal' if source_widget.get('placement') == 'My Work Center' else None)
            except (ValueError, frappe.PermissionError):
                result = None
            return {'status': 'available', 'count': result['value'], 'surface': 'Configured page'} if result else {'status': 'restricted'}
        if source_widget.get('data_source_type') == 'DocType' and source_widget.get('widget_type') == 'List' and source_widget.get('provider_method') == 'qorg.qorg.experience.widget_record_list.get_record_list':
            from qorg.qorg.experience.widget_record_list import get_record_list
            try:
                result = get_record_list(source_widget, scope='personal' if source_widget.get('placement') == 'My Work Center' else None)
            except (ValueError, frappe.PermissionError):
                result = None
            return {'status': 'available', 'count': result['total'], 'surface': 'Configured page'} if result else {'status': 'restricted'}
        if source_widget and source_widget.enabled and source_widget.data_source_type == 'DocType' and source_widget.widget_type in ('Chart', 'Table') and source_widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_metric':
            from qorg.qorg.experience.widget_data_sources import get_grouped_data
            source_widget.data_group_field = frappe.db.get_value('Widget Definition', record_name, 'data_group_field')
            source_widget.item_limit = frappe.db.get_value('Widget Definition', record_name, 'item_limit')
            try:
                grouped = get_grouped_data(source_widget, scope='personal' if source_widget.get('placement') == 'My Work Center' else None)
            except Exception:
                grouped = None
            if grouped is None:
                return {'status': 'restricted', 'reason': 'Grouped source is unavailable or exceeds its safe limit.'}
            return {'status': 'available', 'widget_key': widget_key, 'surface': 'Configured page',
                    'placement': 'Data Views', 'count': grouped['total'],
                    'reason': 'Link this definition from a page Metric Cards row to display the chart or table.'}
        if source_widget and source_widget.enabled and source_widget.data_source_type == 'DocType' and source_widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_metric':
            from qorg.qorg.experience.widget_data_sources import get_metric
            try:
                result = get_metric(source_widget, scope='personal' if source_widget.get('placement') == 'My Work Center' else None)
            except (ValueError, TypeError):
                result = None
            if result is None:
                return {'status': 'restricted', 'reason': 'Source is invalid or unavailable to this user.'}
            return {'status': 'available', 'widget_key': widget_key,
                    'placement': 'Metric Cards', 'surface': 'Configured page',
                    'count': result['value'], 'valid_routes': 1,
                    'reason': 'Link this definition from a page Metric Cards row.'}
    if record_name and source_widget and source_widget.enabled and source_widget.data_source_type == 'Report' and source_widget.provider_method == 'qorg.qorg.experience.widget_data_sources.get_report_metric':
        if source_widget.get('placement') == 'My Work Center':
            return {'status': 'restricted', 'reason': 'Report cannot guarantee personal work scope.'}
        from qorg.qorg.experience.widget_data_sources import get_report_metric
        try:
            report_value = get_report_metric(source_widget)
        except Exception:
            report_value = None
        if report_value is None:
            return {'status': 'restricted', 'reason': 'Report source is unavailable or not permitted.'}
        return {'status': 'available', 'widget_key': widget_key, 'surface': 'Configured page',
                'placement': 'Metric Cards', 'count': report_value['value'], 'valid_routes': 1,
                'reason': 'Link this report metric from a page Metric Cards row.'}
    metric = next((d for d in KPI_DEFINITIONS if d['key'] == widget_key), None)
    if metric:
        record_name = frappe.db.get_value('Widget Definition', {'widget_key': widget_key}, 'name')
        record = (frappe.db.get_value('Widget Definition', record_name,
            ['enabled', 'widget_key', 'widget_type', 'metric_source_doctype'], as_dict=True)
            if record_name else None)
        if not record or not record.enabled or record.widget_type != 'Metric' or record.metric_source_doctype != metric['doctype']:
            return {'status': 'unsupported', 'reason': 'This metric definition is disabled or its source does not match the registered KPI.'}
        result = _count(metric, None, user=frappe.session.user)
        if result is None:
            return {'status': 'restricted', 'reason': 'Metric data is unavailable or not permitted for the current user.'}
        return {'status': 'available', 'widget_key': widget_key,
                'placement': 'Metric Cards', 'surface': 'executive-brief',
                'provider': 'qorg.qorg.experience.executive_brief._count',
                'count': result['value'], 'valid_routes': int(bool(result.get('route'))),
                'duplicated_in_page': None,
                'reason': 'To display this metric, link it from an Executive Brief Metric Cards row in Experience Settings.'}
    if widget_key not in {'my_work_assignments', 'attention_center', 'executive_metrics'}:
        return {'status': 'unsupported', 'reason': 'This widget has no implemented page binding.'}
    definition = BUILTINS[widget_key]
    surface = 'executive-brief' if widget_key == 'executive_metrics' else 'my-work-center'
    result = {'status': 'available', 'widget_key': widget_key, 'placement': definition['placement'],
              'surface': surface, 'provider': definition['provider'], 'count': None,
              'valid_routes': None, 'duplicated_in_page': None}
    if widget_key == 'executive_metrics':
        result['status'] = 'configuration_only'
        result['reason'] = 'Executive metrics are shown in Executive Brief; preview live values on that page.'
        return result
    from qorg.qorg.experience.my_work import build_my_work
    work = build_my_work(user=frappe.session.user, limit=50)
    widget = next((w for w in work.get('widgets', []) if w.get('key') == widget_key), None)
    if not widget:
        result['status'] = 'not_visible'
        result['reason'] = 'Not enabled or not selected by the effective profile for this user.'
        return result
    items = widget.get('items') or []
    result['count'] = widget.get('count', len(items))
    result['valid_routes'] = sum(isinstance(i.get('route'), list) and
        len(i['route']) >= 2 and i['route'][0] in ('Form', 'List', 'query-report', 'Workspaces') for i in items)
    identities = {i.get('action_id') or (i.get('provider'), i.get('key')) for i in work.get('items', [])}
    result['duplicated_in_page'] = sum((i.get('action_id') or (i.get('provider'), i.get('key'))) in identities for i in items)
    result['status'] = 'ready' if items else 'empty'
    result['reason'] = ('Items already shown in the main work panels are suppressed in Additional Work Views.'
                        if result['duplicated_in_page'] else 'No duplicate items in the main panels.')
    return result
