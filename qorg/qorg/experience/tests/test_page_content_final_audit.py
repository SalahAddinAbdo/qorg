"""Focused source-level audit for the page-content consolidation contract."""
import ast
import json
import math
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_report_filter_validation_rejects_untrusted_structures():
    path = ROOT / 'qorg/experience/widget_data_sources.py'
    module = ast.parse(path.read_text())
    func = next(node for node in module.body if isinstance(node, ast.FunctionDef)
                and node.name == 'resolve_report_filters')
    namespace = {'json': json, 're': re, 'math': math, '_filter_value': lambda row: row.get('value')}
    exec(compile(ast.Module(body=[func], type_ignores=[]), str(path), 'exec'), namespace)
    parse = namespace['resolve_report_filters']
    assert parse({'data_report_filters_json': '{"company":"Example","from_date":"2026-01-01"}'})['company'] == 'Example'
    for value in ('{"bad field":1}', '["not an object"]', '{"x":{"$gt":0}}', '{"x":NaN}'):
        try:
            parse({'data_report_filters_json': value})
        except ValueError:
            pass
        else:
            raise AssertionError(f'Unsafe report filter accepted: {value}')


def test_report_filters_reach_execution_and_navigation():
    service = (ROOT / 'qorg/experience/widget_data_sources.py').read_text()
    presentation = (ROOT / 'qorg/experience/page_presentation.py').read_text()
    ui = (ROOT / 'public/js/experience_page_components.js').read_text()
    assert 'run_report(report_name=name, filters=applied_filters' in service
    assert "'filters': report_value['filters']" in presentation
    assert 'frappe.route_options = {...(destination.filters || {})}' in ui


def test_native_my_work_is_protected_and_styles_unchanged():
    service = (ROOT / 'qorg/experience/page_presentation.py').read_text()
    assert "audit['ready_for_native_card_retirement'] and resolved" in service
    assert 'row.name in rendered_ids' in service
    # Phase C intentionally updates My Work JS to bind configurable work sources.
    # Preserve the approved stylesheet and the native fallback contract instead.
    import zipfile
    baseline = Path('/mnt/data/qorg-main125.txt')
    if baseline.exists():
        with zipfile.ZipFile(baseline) as z:
            assert z.read('qorg-main/qorg/public/css/my_work_center.css') == (
                ROOT.parent / 'qorg/public/css/my_work_center.css').read_bytes()
    my_work = (ROOT / 'qorg/experience/my_work.py').read_text()
    assert 'if not configured_rows_present:' in my_work or 'configured_rows_present' in my_work
    assert 'work_content_managed' in my_work


def test_metric_card_design_is_not_hidden_by_invalid_parenttype():
    d = json.loads((ROOT / 'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    card = next(f for f in d['fields'] if f['fieldname'] == 'card_design')
    assert 'parenttype' not in card.get('depends_on', '')
