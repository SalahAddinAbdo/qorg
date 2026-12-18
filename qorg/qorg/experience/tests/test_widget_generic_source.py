from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[3]
def test_generic_source_contract():
    schema=json.loads((ROOT/'qorg/doctype/widget_definition/widget_definition.json').read_text())
    fields={f.get('fieldname'):f for f in schema['fields']}
    assert fields['data_source_type']['fieldtype']=='Select'
    assert fields['data_aggregate']['options']=='Count\nSum'
    code=(ROOT/'qorg/experience/widget_data_sources.py').read_text()
    assert 'frappe.get_list(' in code and "frappe.has_permission(doctype, 'read')" in code
    assert 'eval(' not in code and 'frappe.get_attr(' not in code
def test_generic_page_binding():
    source=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert 'get_metric(widget, filters)' in source
    assert 'widget_cards.append' in source

def test_report_adapter_contract():
    code=(ROOT/'qorg/experience/widget_data_sources.py').read_text()
    assert 'from frappe.desk.query_report import run as run_report' in code
    assert "frappe.has_permission('Report', 'read', doc=report)" in code
    assert 'len(rows) >= 1000' in code
    source=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert 'get_report_metric(widget)' in source
    assert "'click_action': 'Open Report'" in source

def test_chart_table_integration():
    backend=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert 'get_grouped_data(widget, filters)' in backend
    assert "'content_widgets': content_widgets" in backend
    js=(ROOT/'public/js/experience_page_components.js').read_text()
    assert 'experience-content-widgets' in js and 'experience-content-bars' in js

def test_report_required_filters_and_source_validation():
    source=(ROOT/'qorg/experience/widget_data_sources.py').read_text()
    assert "raise ValueError('Report filter contract has not been verified')" in source
    assert 'frappe.has_permission(report.ref_doctype' in source
    widget=(ROOT/'qorg/doctype/widget_definition/widget_definition.py').read_text()
    assert 'Report sources currently support Metric widgets only' in widget
