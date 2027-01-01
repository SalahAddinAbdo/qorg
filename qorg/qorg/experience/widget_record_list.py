"""Permission-aware generic Record List for one DocType.

This does not replace My Work's workflow/attention providers. The same row
contract can be reused in Executive Brief and My Work without page-specific SQL.
"""
from __future__ import annotations

ORDER = {
    'Modified (Newest First)': 'modified desc',
    'Modified (Oldest First)': 'modified asc',
    'Created (Newest First)': 'creation desc',
    'Created (Oldest First)': 'creation asc',
}
ALLOWED_FIELDS = {'Data','Select','Link','Check','Date','Datetime','Int','Float','Currency','Percent','Small Text','Read Only'}


def _resolved_field(name, meta):
    return (meta.title_field if meta.title_field and meta.get_field(meta.title_field) else 'name') if name == 'title' else name


def _enabled(value):
    return value not in (0, False, '0')


def _columns(widget, meta):
    configured = widget.get('list_column_rows') or []
    if configured:
        if len(configured) > 6:
            raise ValueError('Record List supports at most six columns')
        names = [row.get('fieldname') for row in configured if _enabled(row.get('enabled', 1))]
        if any(not name for name in names):
            raise ValueError('Choose a field for every visible Record List column')
    else:
        names = None
    raw = (widget.get('list_columns') or '').strip()
    names = names if names is not None else ([s.strip() for s in raw.split(',') if s.strip()] if raw else [
        name for name in ('status','due_date') if meta.get_field(name)])
    if len(names) > 6 or len(set(names)) != len(names):
        raise ValueError('Record List supports at most six unique columns')
    # 'title' is a presentation alias, not necessarily a DocType field.
    # Resolve it to the title field (or name) before validation and querying.
    names = [_resolved_field(name, meta) for name in names]
    if len(set(names)) != len(names):
        raise ValueError('Record List columns resolve to duplicate fields')
    for name in names:
        if name not in ('name','owner','creation','modified','docstatus'):
            df = meta.get_field(name)
            if not df or df.fieldtype not in ALLOWED_FIELDS:
                raise ValueError('Unsupported Record List column')
    return names


def validate_record_list(widget):
    import frappe
    if widget.get('data_source_type') != 'DocType' or widget.get('widget_type') != 'List':
        raise ValueError('Record List requires one DocType')
    source = widget.get('metric_source_doctype')
    if not source or not frappe.db.exists('DocType', source):
        raise ValueError('Select an existing DocType')
    meta = frappe.get_meta(source)
    if meta.istable or meta.issingle:
        raise ValueError('Record List requires an ordinary DocType')
    _columns(widget, meta)
    if (widget.get('list_order_by') or 'Modified (Newest First)') not in ORDER:
        raise ValueError('Unsupported Record List order')
    if (widget.get('record_action_type') or 'Open Record') not in ('Open Record','No Action'):
        raise ValueError('Unsupported Record List action')
    from qorg.qorg.experience.widget_data_sources import validate_widget_filters
    validate_widget_filters(widget)


def get_record_list(widget, filters=None, *, scope=None, company=None):
    import frappe
    validate_record_list(widget)
    source = widget.get('metric_source_doctype')
    if not frappe.has_permission(source,'read'):
        return None
    from qorg.qorg.experience.widget_data_sources import resolve_widget_filters
    applied = resolve_widget_filters(widget, filters)
    if scope == "personal":
        from qorg.qorg.experience.work_scope import personal_filters
        applied = personal_filters(source, applied, company=company)
        if applied is None:
            return None
    meta = frappe.get_meta(source)
    cols = _columns(widget, meta)
    title_field = meta.title_field if meta.title_field and meta.get_field(meta.title_field) else 'name'
    fields = list(dict.fromkeys(['name',title_field]+cols))
    limit = max(1, min(50, int(widget.get('item_limit') or 5)))
    counted = frappe.get_list(source, filters=applied, fields=[{"COUNT":"name", "as":"value"}], limit_page_length=1)
    total = int((counted[0].get("value") if counted else 0) or 0)
    records = frappe.get_list(source,filters=applied,fields=fields,
                              order_by=ORDER[widget.get('list_order_by') or 'Modified (Newest First)'],
                              limit_page_length=limit)
    configured_labels = {_resolved_field(row.get('fieldname'), meta): row.get('label')
                         for row in (widget.get('list_column_rows') or [])
                         if _enabled(row.get('enabled', 1)) and row.get('label')}
    field_labels = {name: configured_labels.get(name) or (meta.get_field(name).label if meta.get_field(name) else ('Name' if name == 'name' else name)) for name in cols}
    actionable = widget.get('record_action_type') != 'No Action' and _enabled(widget.get('show_item_actions', 1))
    return {'kind':'list','doctype':source,'filters':applied,'total':total,
        'item_limit':limit, 'display_style':widget.get('display_style') or 'List',
        'show_empty_state':_enabled(widget.get('show_empty_state', 1)),
        'show_item_count':_enabled(widget.get('show_item_count', 1)),
        'show_item_actions':actionable, 'rows':[
        {'doctype':source,'name':record['name'],
         'title':str(record.get(title_field) or record['name']),
         'status':record.get('status'), 'due_date':record.get('due_date'),
         'columns':{name:record.get(name) for name in cols},
         'column_order':cols,
         'column_labels':field_labels,
         'route':['Form',source,record['name']] if actionable else None}
        for record in records]}
