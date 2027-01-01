"""Restricted, permission-aware multi-DocType COUNT provider.

No arbitrary SQL, expressions, cross-DocType joins or implicit report filters.
Every source is counted independently under the current Frappe user.
"""
from __future__ import annotations
import json
from decimal import Decimal

MAX_SOURCES = 5
MAX_FILTERS = 3
ALLOWED_FILTER_OPERATORS = frozenset({'=', '!=', '>', '>=', '<', '<=', 'in', 'is'})


def parse_sources(raw):
    """Validate a bounded, explicit schema before touching Frappe."""
    try:
        sources = json.loads(raw) if isinstance(raw, str) else raw
    except (ValueError, TypeError) as exc:
        raise ValueError('Multi-source configuration must be valid JSON') from exc
    if not isinstance(sources, list) or not 2 <= len(sources) <= MAX_SOURCES:
        raise ValueError('Choose between two and five source DocTypes')
    result = []
    names = set()
    for entry in sources:
        if not isinstance(entry, dict) or set(entry) - {'doctype', 'filters'}:
            raise ValueError('Unsupported multi-source entry')
        doctype = entry.get('doctype')
        if not isinstance(doctype, str) or not doctype.strip() or doctype in names:
            raise ValueError('Source DocTypes must be unique and nonempty')
        names.add(doctype)
        filters = entry.get('filters') or []
        if not isinstance(filters, list) or len(filters) > MAX_FILTERS:
            raise ValueError('A source supports at most three filters')
        normalized = []
        seen_fields = set()
        for f in filters:
            if not isinstance(f, dict) or set(f) != {'field', 'operator', 'value'}:
                raise ValueError('Each filter requires field, operator and value')
            field, operator, value = f['field'], f['operator'], f['value']
            if not isinstance(field, str) or not field.isidentifier() or field in seen_fields or operator not in ALLOWED_FILTER_OPERATORS:
                raise ValueError('Invalid source filter field or operator')
            if operator == 'in':
                if not isinstance(value, list) or not 1 <= len(value) <= 20 or any(not isinstance(v, (str, int, float, bool)) or (isinstance(v, float) and not Decimal(str(v)).is_finite()) for v in value):
                    raise ValueError('IN requires 1-20 scalar values')
            elif operator == 'is' and value not in ('set', 'not set'):
                raise ValueError('Invalid Is Set filter')
            elif not isinstance(value, (str, int, float, bool)) or isinstance(value, float) and not Decimal(str(value)).is_finite():
                raise ValueError('Source filter value must be a finite scalar')
            seen_fields.add(field)
            normalized.append([field, operator, value])
        result.append({'doctype': doctype, 'filters': normalized})
    return result


def validate_sources(raw):
    """Validate DocType metadata and user-readable fields in the current context."""
    import frappe
    sources = parse_sources(raw)
    for entry in sources:
        doctype = entry['doctype']
        if not frappe.db.exists('DocType', doctype):
            raise ValueError('Multi-source DocType does not exist')
        meta = frappe.get_meta(doctype)
        if meta.issingle or meta.istable:
            raise ValueError('Multi-source counts require ordinary DocTypes')
        for field, operator, value in entry['filters']:
            df = meta.get_field(field)
            if field not in ('name', 'owner', 'creation', 'modified', 'docstatus') and not df:
                raise ValueError('Unknown source filter field')
            if df and df.fieldtype in ('Table', 'Table MultiSelect', 'HTML', 'Button', 'Section Break', 'Column Break', 'Tab Break'):
                raise ValueError('Unsupported source filter field type')
    return sources



def resolve_sources(widget):
    """Use simple source rows or the legacy filtered-source definition, never both."""
    rows = widget.get('source_doctypes') or []
    legacy = widget.get('multi_source_json')
    if rows:
        if legacy and str(legacy).strip() not in ('', '[]'):
            raise ValueError('Choose source rows or legacy source JSON, not both.')
        names = [row.get('source_doctype') for row in rows]
        if not 2 <= len(names) <= MAX_SOURCES or any(not n for n in names) or len(set(names)) != len(names):
            raise ValueError('Choose two to five distinct source DocTypes.')
        # One filter per source row, with dynamic values resolved under the
        # current user. Legacy JSON remains available for complex older rules.
        from qorg.qorg.experience.widget_data_sources import _filter_value
        result = []
        for row in rows:
            field = row.get('filter_field')
            predicates = []
            if field:
                op = row.get('filter_operator') or '='
                if op not in ('=', '!=', '>', '>=', '<', '<=', 'Is Set', 'Is Not Set'):
                    raise ValueError('Unsupported source filter operator')
                if op in ('Is Set', 'Is Not Set'):
                    predicates.append({'field': field, 'operator': 'is',
                                       'value': 'set' if op == 'Is Set' else 'not set'})
                else:
                    predicates.append({'field': field, 'operator': op,
                                       'value': _filter_value({
                                           'value_source': row.get('filter_value_source') or 'Fixed Value',
                                           'value': row.get('filter_value')})})
            result.append({'doctype': row.get('source_doctype'), 'filters': predicates})
        return result
    return legacy

def get_multi_metric(widget, *, scope=None, company=None):
    """Fail closed when any source is inaccessible; never show a partial total."""
    import frappe
    if widget.get('data_source_type') != 'Multiple DocTypes' or widget.get('widget_type') != 'Metric':
        raise ValueError('Unsupported multi-source widget type')
    sources = validate_sources(resolve_sources(widget))
    breakdown = []
    total = 0
    for entry in sources:
        doctype = entry['doctype']
        if not frappe.has_permission(doctype, 'read'):
            return None
        filters = entry["filters"]
        if scope == "personal":
            from qorg.qorg.experience.work_scope import personal_filters
            personal = personal_filters(doctype, {field: [op, value] for field, op, value in filters}, company=company)
            if personal is None:
                return None
            filters = [[field, *(value if isinstance(value, (list, tuple)) else ["=", value])]
                       for field, value in personal.items()]
        rows = frappe.get_list(doctype, filters=filters,
                               fields=[{'COUNT': 'name', 'as': 'value'}], limit_page_length=1)
        value = int((rows[0].get('value') if rows else 0) or 0)
        breakdown.append({'doctype': doctype, 'value': value, 'filters': filters})
        total += value
    return {'value': total, 'breakdown': breakdown, 'click_action': 'No Action'}


def get_page_breakdown(page, row_id, company=None):
    """Re-resolve an authorized saved page row; never trust browser breakdown data."""
    import frappe
    from qorg.qorg.experience.page_presentation import build_page_presentation
    if page not in ('executive-brief', 'my-work-center', 'experience-preview'):
        frappe.throw('Unsupported page', frappe.PermissionError)
    if not isinstance(row_id, str) or not row_id or len(row_id) > 140:
        frappe.throw('Invalid page row', frappe.ValidationError)
    response = build_page_presentation(page, company=company)
    matches = [item for item in response.get('page_items') or [] if item.get('row_id') == row_id]
    if len(matches) != 1 or not matches[0].get('widget_definition') or not isinstance(matches[0].get('breakdown'), list):
        frappe.throw('Configured breakdown is unavailable', frappe.PermissionError)
    item = matches[0]
    rows = []
    for source in item['breakdown']:
        doctype = source.get('doctype')
        if not doctype or not frappe.has_permission(doctype, 'read'):
            frappe.throw('Breakdown source is not permitted', frappe.PermissionError)
        filters = source.get('filters') or []
        # These filters came from validated server-side Widget Definition.
        if not isinstance(filters, list):
            frappe.throw('Invalid breakdown filters', frappe.ValidationError)
        rows.append({'doctype': doctype, 'value': source['value'],
                     'filters': {field: [operator, value] for field, operator, value in filters}})
    return {'label': item.get('label'), 'value': item.get('value'),
            'sources': rows, 'company': response.get('company')}
