"""Focused unit checks for plan completion beyond static field presence."""
import importlib.util
import sys
import types
from pathlib import Path
import pytest
ROOT=Path(__file__).resolve().parents[1]

def load(name):
    spec=importlib.util.spec_from_file_location(name,ROOT/(name+'.py'))
    module=importlib.util.module_from_spec(spec);sys.modules[name]=module;spec.loader.exec_module(module)
    return module

def test_provider_allowlist():
    m=load('widget_source_contract')
    assert m.approved_provider('DocType','List').endswith('widget_record_list.get_record_list')
    assert m.approved_provider('Report','Chart') is None

def test_record_list_metadata_and_permission(monkeypatch):
    m=load('widget_record_list')
    frappe=types.ModuleType('frappe')
    frappe.db=types.SimpleNamespace(exists=lambda *a:True)
    meta=types.SimpleNamespace(issingle=False,istable=False,title_field='subject',get_field=lambda f:types.SimpleNamespace(fieldtype='Data'))
    frappe.get_meta=lambda dt:meta
    frappe.has_permission=lambda *a:True
    calls=[]
    frappe.get_list=lambda dt,**kw:(calls.append(kw) or [{'name':'TASK-1','subject':'Sample task','status':'Open'}])
    monkeypatch.setitem(sys.modules,'frappe',frappe)
    source=types.ModuleType('qorg.qorg.experience.widget_data_sources')
    source.validate_widget_filters=lambda w:None
    source.resolve_widget_filters=lambda w,filters:filters or {}
    monkeypatch.setitem(sys.modules,'qorg.qorg.experience.widget_data_sources',source)
    widget={'data_source_type':'DocType','widget_type':'List','metric_source_doctype':'Task',
            'list_columns':'status','record_action_type':'Open Record','item_limit':5}
    result=m.get_record_list(widget,{'status':'Open'})
    assert result['rows'][0]['route']==['Form','Task','TASK-1']
    assert calls[0]['filters']=={'status':'Open'}
    frappe.has_permission=lambda *a:False
    assert m.get_record_list(widget) is None

def test_record_list_rejects_unapproved_columns(monkeypatch):
    m=load('widget_record_list')
    with pytest.raises(ValueError):
        m._columns({'list_columns':'secret,secret'},types.SimpleNamespace(get_field=lambda f:None))

def test_schema_and_rendering_are_connected():
    p=(ROOT/'page_presentation.py').read_text()
    js=(ROOT.parent.parent/'public/js/experience_page_components.js').read_text()
    assert 'get_record_list(widget, filters)' in p
    assert "'kind': 'list'" in p
    assert "widget.kind === 'list'" in js
    assert 'frappe.set_route(...r.route)' in js


def test_donut_uses_distribution_total_not_maximum():
    js=(ROOT.parent.parent/'public/js/experience_page_components.js').read_text()
    assert "if (chartType === 'Donut')" in js
    assert 'const count = positive.reduce(' in js
    assert 'value / count * 100' in js
    assert 'conic-gradient' in js
    assert 'experience-donut-legend' in js


def test_page_provider_type_pairing_is_strict():
    source=(ROOT/'page_presentation.py').read_text()
    assert "widget.widget_type == 'List'" in source
    assert "widget.provider_method == 'qorg.qorg.experience.widget_record_list.get_record_list'" in source
    assert "widget.widget_type in ('Metric', 'Chart', 'Table')" in source


def test_report_click_preserves_resolved_filters():
    source=(ROOT/'page_presentation.py').read_text()
    js=(ROOT.parent.parent/'public/js/experience_page_components.js').read_text()
    assert "'report_filters': report_value['filters']" in source
    assert 'filters: item.report_filters || {}' in js
    assert "frappe.set_route('query-report', destination.target)" in js


def test_direct_metric_sum_schema_and_guard():
    import json
    schema=json.loads((ROOT.parent/'doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields={f['fieldname']:f for f in schema['fields']}
    assert fields['direct_aggregate']['options'].splitlines()==['Count','Sum']
    assert fields['direct_value_field']['fieldtype']=='Autocomplete'
    assert 'Direct Sum requires a valid numeric field' in (ROOT/'page_presentation.py').read_text()
    assert "{'SUM': field, 'as': 'value'}" in (ROOT/'workspace_presentation.py').read_text()
