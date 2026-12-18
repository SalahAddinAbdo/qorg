"""Validated, permission-aware generic metric source adapter.

No dynamic Python imports or arbitrary SQL are evaluated from Widget Definition.
"""
from __future__ import annotations
from decimal import Decimal
import frappe

NUMERIC = {'Int', 'Float', 'Currency', 'Percent'}
AGGREGATES = {'Count', 'Sum'}


def validate_source(doc):
    if doc.get('data_source_type') != 'DocType':
        return
    if doc.widget_type not in ('Metric', 'Chart', 'Table'):
        frappe.throw('Unsupported DocType widget type.')
    doctype = doc.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype):
        frappe.throw('Choose an existing source DocType.')
    aggregate = doc.get('data_aggregate') or 'Count'
    if aggregate not in AGGREGATES:
        frappe.throw('Unsupported aggregation.')
    if doc.widget_type in ('Chart', 'Table'):
        group = doc.get('data_group_field')
        df = frappe.get_meta(doctype).get_field(group) if group else None
        if not df or df.fieldtype not in ('Select', 'Link', 'Data', 'Check'):
            frappe.throw('Choose a supported grouping field.')
    if doc.widget_type == 'Metric' and aggregate == 'Sum':
        field = doc.get('data_value_field')
        meta = frappe.get_meta(doctype)
        df = meta.get_field(field) if field else None
        if not df or df.fieldtype not in NUMERIC:
            frappe.throw('Sum requires a numeric DocType field.')


def get_metric(widget, filters=None):
    """Return a scalar for a trusted DocType with Frappe row permissions applied."""
    if widget.get('data_source_type') != 'DocType' or widget.get('widget_type') != 'Metric':
        raise ValueError('Unsupported generic metric source')
    doctype = widget.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype) or not frappe.has_permission(doctype, 'read'):
        return None
    aggregate = widget.get('data_aggregate') or 'Count'
    if aggregate not in AGGREGATES:
        raise ValueError('Unsupported aggregation')
    filters = filters or {}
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
def validate_report_source(widget):
    name = widget.get('data_report')
    if not name or not frappe.db.exists('Report', name):
        frappe.throw('Select an existing Report.')
    report = frappe.get_doc('Report', name)
    if report.report_type not in ('Script Report', 'Query Report'):
        frappe.throw('Only Script Report and Query Report are supported.')
    if not report.ref_doctype:
        frappe.throw('Report must reference a DocType for permission checks.')
    if not frappe.has_permission(report.ref_doctype, 'read') or not frappe.has_permission('Report', 'read', doc=report):
        frappe.throw('Not permitted to configure this report source.', frappe.PermissionError)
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
    report = frappe.get_doc('Report', name)
    if (report.report_type not in ('Script Report', 'Query Report') or not report.ref_doctype
            or not frappe.has_permission(report.ref_doctype, 'read')
            or not frappe.has_permission('Report', 'read', doc=report)):
        return None
    field = widget.get('data_value_field')
    if not field or not str(field).isidentifier():
        raise ValueError('Invalid report value column')
    # This adapter does not expose report filter inputs. Never run a report
    # requiring filters with an empty filter map and misrepresent its result.
    # Frappe report filters may be defined in JavaScript and cannot be
    # reliably inspected from the Report record alone. This adapter supports
    # only explicitly configured reports known to accept empty filters.
    if not widget.get('data_allow_empty_report_filters'):
        raise ValueError('Report filter contract has not been verified')
    result = run_report(report_name=name, filters={}, ignore_prepared_report=True)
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
    return {'value': float(total), 'doctype': report.ref_doctype, 'filters': {},
            'report': name, 'click_action': 'Open Report'}


# Bounded grouped data for Chart and Table widgets. The same permission-aware
# query powers both renderers, and grouping fields are validated against metadata.
def get_grouped_data(widget, filters=None):
    if widget.get('data_source_type') != 'DocType' or widget.get('widget_type') not in ('Chart', 'Table'):
        raise ValueError('Unsupported grouped widget')
    doctype = widget.get('metric_source_doctype')
    if not doctype or not frappe.db.exists('DocType', doctype) or not frappe.has_permission(doctype, 'read'):
        return None
    group = widget.get('data_group_field')
    meta = frappe.get_meta(doctype)
    df = meta.get_field(group) if group else None
    if not df or df.fieldtype not in ('Select', 'Link', 'Data', 'Check'):
        raise ValueError('Group field must be a supported readable field')
    limit = min(20, max(1, int(widget.get('item_limit') or 10)))
    # A bounded list is intentional. Do not mislabel a partial sample as a full
    # distribution: fail closed when the safe record cap is reached.
    records = frappe.get_list(doctype, filters=filters or {}, fields=['name', group], limit_page_length=1001)
    if len(records) > 1000:
        raise ValueError('Grouped source exceeds safe record limit; use a report or narrow the page filters')
    counts = {}
    for record in records:
        label = str(record.get(group) if record.get(group) not in (None, '') else 'Not Set')
        counts[label] = counts.get(label, 0) + 1
    rows = [{'label': label, 'value': value} for label, value in sorted(counts.items(), key=lambda x: (-x[1], x[0]))[:limit]]
    return {'kind': widget.get('widget_type').lower(), 'rows': rows, 'doctype': doctype,
            'group_field': group, 'total': len(records)}
