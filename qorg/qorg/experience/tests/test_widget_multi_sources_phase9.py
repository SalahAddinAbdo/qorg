"""Restricted multi-DocType COUNT tests without a Frappe server."""
import importlib.util
import json
import sys
import types
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]
FILE=ROOT/'experience/widget_multi_sources.py'
spec=importlib.util.spec_from_file_location('multi_source_phase9',FILE)
mod=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=mod
spec.loader.exec_module(mod)

SOURCES=[{'doctype':'Task','filters':[{'field':'status','operator':'=','value':'Open'}]},
         {'doctype':'ToDo','filters':[{'field':'status','operator':'=','value':'Open'}]}]


def test_two_sources_and_explicit_filters():
    result=mod.parse_sources(json.dumps(SOURCES))
    assert [x['doctype'] for x in result]==['Task','ToDo']
    assert result[0]['filters']==[['status','=','Open']]

@pytest.mark.parametrize('sources', [[],[{'doctype':'Task'}],
    [{'doctype':'Task'},{'doctype':'Task'}],
    [{'doctype':'Task','sql':'select *'},{'doctype':'ToDo'}],
    [{'doctype':'Task','filters':[{'field':'status','operator':'LIKE','value':'%'}]},{'doctype':'ToDo'}]])
def test_rejects_invalid_or_unbounded_sources(sources):
    with pytest.raises(ValueError):mod.parse_sources(sources)


def test_permission_denial_never_returns_partial_total(monkeypatch):
    frappe=types.ModuleType('frappe')
    frappe.db=types.SimpleNamespace(exists=lambda *args:True)
    frappe.get_meta=lambda name:types.SimpleNamespace(issingle=False,istable=False,get_field=lambda field:types.SimpleNamespace(fieldtype='Select'))
    frappe.has_permission=lambda name,action: name!='ToDo'
    called=[]
    frappe.get_list=lambda doctype,**kw:(called.append(doctype) or [{'value':4}])
    monkeypatch.setitem(sys.modules,'frappe',frappe)
    assert mod.get_multi_metric({'data_source_type':'Multiple DocTypes','widget_type':'Metric',
                                  'multi_source_json':json.dumps(SOURCES)}) is None
    assert called==['Task']


def test_successful_counts_are_additive_and_non_navigable(monkeypatch):
    frappe=types.ModuleType('frappe')
    frappe.db=types.SimpleNamespace(exists=lambda *args:True)
    frappe.get_meta=lambda name:types.SimpleNamespace(issingle=False,istable=False,get_field=lambda field:types.SimpleNamespace(fieldtype='Select'))
    frappe.has_permission=lambda *args:True
    frappe.get_list=lambda doctype,**kw:[{'value':3 if doctype=='Task' else 7}]
    monkeypatch.setitem(sys.modules,'frappe',frappe)
    result=mod.get_multi_metric({'data_source_type':'Multiple DocTypes','widget_type':'Metric',
                                  'multi_source_json':json.dumps(SOURCES)})
    assert result['value']==10
    assert result['click_action']=='No Action'
    assert [x['value'] for x in result['breakdown']]==[3,7]


def test_widget_schema_and_page_integration():
    data=json.loads((ROOT/'doctype/widget_definition/widget_definition.json').read_text())
    fields={f['fieldname']:f for f in data['fields']}
    assert 'Multiple DocTypes' in fields['data_source_type']['options'].splitlines()
    assert fields['multi_source_json']['fieldtype']=='Code'
    assert set(data['field_order'])==set(fields)
    page=(ROOT/'experience/page_presentation.py').read_text()
    assert "from qorg.qorg.experience.widget_multi_sources import get_multi_metric" in page
    assert "'click_action': 'Open Breakdown', 'widget_definition': name" in page
