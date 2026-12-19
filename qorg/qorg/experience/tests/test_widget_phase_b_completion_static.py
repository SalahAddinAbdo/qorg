import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_report_filter_table_and_adapter():
    j=json.loads((ROOT/'qorg/doctype/widget_definition/widget_definition.json').read_text())
    assert any(f.get('fieldname')=='report_filter_rows' for f in j['fields'])
    src=(ROOT/'qorg/experience/widget_data_sources.py').read_text()
    ast.parse(src)
    assert 'filters=applied_filters' in src
    assert "'filters': applied_filters" in src
def test_multi_source_table_contract():
    j=json.loads((ROOT/'qorg/doctype/widget_definition/widget_definition.json').read_text())
    assert any(f.get('fieldname')=='source_doctypes' for f in j['fields'])
    src=(ROOT/'qorg/experience/widget_multi_sources.py').read_text()
    ast.parse(src)
    assert 'resolve_sources(widget)' in src
