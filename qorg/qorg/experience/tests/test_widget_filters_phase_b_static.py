from pathlib import Path
import ast, json
ROOT = Path(__file__).resolve().parents[3]

def test_source_filter_metadata_and_contract():
    child = json.loads((ROOT/'qorg/doctype/qorg_widget_filter/qorg_widget_filter.json').read_text())
    widget = json.loads((ROOT/'qorg/doctype/widget_definition/widget_definition.json').read_text())
    assert child['istable'] == 1
    assert any(f['fieldname'] == 'source_filters' and f['options'] == 'QOrg Widget Filter' for f in widget['fields'])

def test_filter_execution_is_server_side():
    p = ROOT/'qorg/experience/widget_data_sources.py'
    text = p.read_text()
    ast.parse(text)
    assert 'resolve_widget_filters(widget, filters)' in text
    assert 'validate_widget_filters(doc)' in text
    assert 'frappe.get_list(doctype, filters=applied_filters' in text
