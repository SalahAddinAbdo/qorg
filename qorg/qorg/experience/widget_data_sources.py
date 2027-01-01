"""Validated, permission-aware generic metric source adapter.

No dynamic Python imports or arbitrary SQL are evaluated from Widget Definition.
"""
from __future__ import annotations
from decimal import Decimal
import frappe

NUMERIC = {'Int', 'Float', 'Currency', 'Percent'}
AGGREGATES = {'Count', 'Sum'}



FILTER_OPERATORS = {'=', '!=', '>', '>=', '<', '<=', 'Is Set', 'Is Not Set'}
FILTER_FIELD_TYPES = {'Data', 'Select', 'Link', 'Dynamic Link', 'Check', 'Int', 'Float',
                      'Currency', 'Percent', 'Date', 'Datetime', 'Time', 'Small Text'}

def _source_filter_rows(widget):
    return widget.get('source_filters') or []

def _filter_value(row):
    source = row.get('value_source') or 'Fixed Value'
    if source == 'Fixed Value':
        value = row.get('value')
        if value is None or str(value) == '':
            raise ValueError('Enter a value for the selected source filter.')
        return value
    if source == 'Current User':
        return frappe.session.user
    if source == 'Today':
        from frappe.utils import today
        return today()
    if source == 'Current Company':
        value = frappe.defaults.get_user_default('Company')
        if not value:
            raise ValueError('Current Company is not configured for this user.')
        return value
    raise ValueError('Unsupported filter value source.')

def validate_widget_filters(widget):
    rows = _source_filter_rows(widget)
    if not rows:
        return
    if widget.get('data_source_type') != 'DocType':
        raise ValueError('Source Filters are supported for DocType sources only.')
    if len(rows) > 20:
        raise ValueError('A widget can have at most 20 source filters.')
    doctype = widget.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype):
        raise ValueError('Select an existing DocType before adding filters.')
    meta = frappe.get_meta(doctype)
    seen = set()
    for row in rows:
        name = row.get('fieldname')
        df = meta.get_field(name) if name else None
        if name not in ('name', 'owner', 'creation', 'modified', 'docstatus') and (not df or df.fieldtype not in FILTER_FIELD_TYPES):
            raise ValueError('Choose a supported DocType filter field.')
        if name in seen:
            raise ValueError('Each filter field can be used only once.')
        seen.add(name)
        op = row.get('operator') or '='
        if op not in FILTER_OPERATORS:
            raise ValueError('Unsupported source filter operator.')
        if op not in ('Is Set', 'Is Not Set'):
            source = row.get('value_source') or 'Fixed Value'
            if source not in ('Fixed Value', 'Current User', 'Current Company', 'Today'):
                raise ValueError('Unsupported filter value source.')
            if source == 'Fixed Value' and (row.get('value') is None or str(row.get('value')) == ''):
                raise ValueError('Enter a value for the selected source filter.')

def resolve_widget_filters(widget, filters=None):
    """Merge page filters with validated widget predicates; never override source constraints."""
    validate_widget_filters(widget)
    result = dict(filters or {}) if isinstance(filters or {}, dict) else {}
    for row in _source_filter_rows(widget):
        name = row.get('fieldname')
        op = row.get('operator') or '='
        if op in ('Is Set', 'Is Not Set'):
            predicate = ['is', 'set' if op == 'Is Set' else 'not set']
        else:
            value = _filter_value(row)
            predicate = value if op == '=' else [op, value]
        def canonical(value):
            return tuple(value) if isinstance(value, (list, tuple)) else ('=', value)
        if name in result and canonical(result[name]) != canonical(predicate):
            raise ValueError('Page filter conflicts with Widget Definition filter.')
        result[name] = predicate
    return result

def validate_source(doc):
    if doc.get('data_source_type') != 'DocType':
        return
    try:
        validate_widget_filters(doc)
    except ValueError as exc:
        frappe.throw(str(exc))
    if doc.widget_type not in ('Metric', 'Chart', 'Table'):
        frappe.throw('Unsupported DocType widget type.')
    doctype = doc.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype):
        frappe.throw('Choose an existing source DocType.')
    if frappe.get_meta(doctype).istable or frappe.get_meta(doctype).issingle:
        frappe.throw('Choose an ordinary source DocType.')
    aggregate = doc.get('data_aggregate') or 'Count'
    if aggregate not in AGGREGATES:
        frappe.throw('Unsupported aggregation.')
    if doc.widget_type in ('Chart', 'Table'):
        group = doc.get('data_group_field')
        df = frappe.get_meta(doctype).get_field(group) if group else None
        if group != 'docstatus' and (not df or df.fieldtype not in ('Select', 'Link', 'Data', 'Check')):
            frappe.throw('Choose a supported grouping field.')
    if doc.widget_type == 'Metric' and aggregate == 'Sum':
        field = doc.get('data_value_field')
        meta = frappe.get_meta(doctype)
        df = meta.get_field(field) if field else None
        if not df or df.fieldtype not in NUMERIC:
            frappe.throw('Sum requires a numeric DocType field.')


def get_metric(widget, filters=None, *, scope=None, company=None):
    """Return a scalar for a trusted DocType with Frappe row permissions applied."""
    if widget.get('data_source_type') != 'DocType' or widget.get('widget_type') != 'Metric':
        raise ValueError('Unsupported generic metric source')
    doctype = widget.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype) or not frappe.has_permission(doctype, 'read'):
        return None
    aggregate = widget.get('data_aggregate') or 'Count'
    if aggregate not in AGGREGATES:
        raise ValueError('Unsupported aggregation')
    filters = resolve_widget_filters(widget, filters)
    if scope == "personal":
        from qorg.qorg.experience.work_scope import personal_filters
        filters = personal_filters(doctype, filters, company=company)
        if filters is None:
            return None
    if aggregate == 'Count':
        fields = [{'COUNT': 'name', 'as': 'value'}]
    else:
        field = widget.get('data_value_field')
        df = frappe.get_meta(doctype).get_field(field) if field else None
        if not df or df.fieldtype not in NUMERIC:
            raise ValueError('Invalid numeric field')
        fields = [{'SUM': field, 'as': 'value'}]
    result = frappe.get_list(doctype, filters=filters, fields=fields, limit_page_length=1)
    raw = (result[0].get('value') if result else 0) or 0
    value = int(raw) if aggregate == 'Count' else float(Decimal(str(raw)))
    return {'value': value, 'doctype': doctype, 'filters': filters}


# Report sources are executed only through Frappe's report API, never by
# importing arbitrary report modules or evaluating SQL supplied by a widget.

def resolve_report_filters(widget):
    """Resolve only explicitly configured scalar report parameters."""
    import re, json
    rows = widget.get('report_filter_rows') or []
    legacy = widget.get('data_report_filters_json')
    if rows and legacy and str(legacy).strip() not in ('', '{}'):
        raise ValueError('Use either Report Filters rows or legacy JSON, not both.')
    if rows:
        if len(rows) > 20:
            raise ValueError('At most 20 report filters are supported.')
        result = {}
        for row in rows:
            key = row.get('filter_key')
            if not isinstance(key, str) or not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,63}', key) or key in result:
                raise ValueError('Invalid or repeated report filter name.')
            result[key] = _filter_value(row)
        return result
    if not legacy or str(legacy).strip() in ('', '{}'):
        return {}
    try:
        obj = json.loads(legacy)
    except (TypeError, ValueError) as exc:
        raise ValueError('Invalid legacy report filter JSON.') from exc
    if not isinstance(obj, dict) or len(obj) > 20:
        raise ValueError('Report filters must be a bounded object.')
    for key, value in obj.items():
        if not isinstance(key, str) or not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_]{0,63}', key) or not isinstance(value, (str, int, float, bool)):
            raise ValueError('Report filters must contain scalar values.')
        if isinstance(value, float):
            from math import isfinite
            if not isfinite(value):
                raise ValueError('Non-finite report filter value.')
    return obj

def validate_report_source(widget):
    name = widget.get('data_report')
    if not name or not frappe.db.exists('Report', name):
        frappe.throw('Select an existing Report.')
    report = frappe.get_doc('Report', name)
    if report.report_type not in ('Script Report', 'Query Report'):
        frappe.throw('Only Script Report and Query Report are supported.')
    if not report.ref_doctype:
        frappe.throw('Report must reference a DocType for permission checks.')
    from qorg.qorg.design_system.api import _get_permitted_report
    if not _get_permitted_report(name):
        frappe.throw('Not permitted to configure this report source.', frappe.PermissionError)
    try:
        resolve_report_filters(widget)
    except ValueError as exc:
        frappe.throw(str(exc))
    field = widget.get('data_value_field')
    if not field or not str(field).isidentifier():
        frappe.throw('Choose a valid report result column name.')


def get_report_metric(widget):
    """Aggregate a named numeric report column, with a bounded result set.

    Reject truncated results instead of presenting an incorrect total.
    """
    from frappe.desk.query_report import run as run_report
    name = widget.get('data_report')
    if not name or not frappe.db.exists('Report', name):
        return None
    # Restrict the configured source type before native permission resolution;
    # native get_report_doc may resolve a Custom Report to its base report.
    report = frappe.get_doc('Report', name)
    if report.report_type not in ('Script Report', 'Query Report') or not report.ref_doctype:
        return None
    from qorg.qorg.design_system.api import _get_permitted_report
    if not _get_permitted_report(name):
        return None
    field = widget.get('data_value_field')
    if not field or not str(field).isidentifier():
        raise ValueError('Invalid report value column')
    # This adapter does not expose report filter inputs. Never run a report
    # requiring filters with an empty filter map and misrepresent its result.
    # Frappe report filters may be defined in JavaScript and cannot be
    # reliably inspected from the Report record alone. This adapter supports
    # only explicitly configured reports known to accept empty filters.
    applied_filters = resolve_report_filters(widget)
    if not applied_filters and not widget.get('data_allow_empty_report_filters'):
        raise ValueError('Report filter contract has not been verified')
    result = run_report(report_name=name, filters=applied_filters, ignore_prepared_report=True)
    columns = result.get('columns') or []
    keys = [c.get('fieldname') if isinstance(c, dict) else str(c).split(':')[0] for c in columns]
    if field not in keys:
        raise ValueError('Report column not found')
    rows = result.get('result') or []
    if result.get('skip_total_row') is False and rows and isinstance(rows[-1], dict) and rows[-1].get('is_total_row'):
        rows = rows[:-1]
    if len(rows) >= 1000:
        raise ValueError('Report exceeds safe aggregation limit')
    total = Decimal('0')
    for row in rows:
        value = row.get(field) if isinstance(row, dict) else row[keys.index(field)]
        if value is None or value == '':
            continue
        try:
            total += Decimal(str(value))
        except (ValueError, TypeError, ArithmeticError):
            raise ValueError('Report column contains non-numeric values') from None
    if not total.is_finite():
        raise ValueError('Non-finite report total')
    return {'value': float(total), 'doctype': report.ref_doctype, 'filters': applied_filters,
            'report': name, 'click_action': 'Open Report'}


# Bounded grouped data for Chart and Table widgets. The same permission-aware
# query powers both renderers, and grouping fields are validated against metadata.
def get_grouped_data(widget, filters=None, *, scope=None, company=None):
    if widget.get('data_source_type') != 'DocType' or widget.get('widget_type') not in ('Chart', 'Table'):
        raise ValueError('Unsupported grouped widget')
    doctype = widget.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype) or not frappe.has_permission(doctype, 'read'):
        return None
    group = widget.get('data_group_field')
    meta = frappe.get_meta(doctype)
    df = meta.get_field(group) if group else None
    if group != 'docstatus' and (not df or df.fieldtype not in ('Select', 'Link', 'Data', 'Check')):
        raise ValueError('Group field must be a supported readable field')
    limit = min(20, max(1, int(widget.get('item_limit') or 10)))
    # A bounded list is intentional. Do not mislabel a partial sample as a full
    # distribution: fail closed when the safe record cap is reached.
    applied_filters = resolve_widget_filters(widget, filters)
    if scope == "personal":
        from qorg.qorg.experience.work_scope import personal_filters
        applied_filters = personal_filters(doctype, applied_filters, company=company)
        if applied_filters is None:
            return None
    records = frappe.get_list(doctype, filters=applied_filters, fields=['name', group], limit_page_length=1001)
    if len(records) > 1000:
        raise ValueError('Grouped source exceeds safe record limit; use a report or narrow the page filters')
    counts = {}
    for record in records:
        label = ({0: 'Draft', 1: 'Submitted', 2: 'Cancelled'}.get(int(record.get(group) or 0), 'Unknown') if group == 'docstatus' else str(record.get(group) if record.get(group) not in (None, '') else 'Not Set'))
        counts[label] = counts.get(label, 0) + 1
    rows = [{'label': label, 'value': value} for label, value in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:limit]]
    return {'kind': widget.get('widget_type').lower(), 'rows': rows, 'omitted_count': len(records) - sum(r['value'] for r in rows), 'doctype': doctype,
            'group_field': group, 'filters': applied_filters, 'total': len(records)}
