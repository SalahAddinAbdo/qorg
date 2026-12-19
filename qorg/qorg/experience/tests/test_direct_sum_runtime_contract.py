"""Unit-level Count/Sum behavior under a stubbed permission-scoped Frappe ORM."""
import importlib.util
import sys
import types
from pathlib import Path

FILE=Path(__file__).resolve().parents[1]/'workspace_presentation.py'

def load(monkeypatch, values):
    frappe=types.ModuleType('frappe')
    frappe.get_meta=lambda dt:types.SimpleNamespace(get_field=lambda f:types.SimpleNamespace(fieldtype='Currency') if f=='amount' else None)
    calls=[]
    def get_list(dt, **kwargs):
        calls.append((dt,kwargs))
        return [{'value':values}]
    frappe.get_list=get_list
    frappe.log_error=lambda **kwargs:None
    frappe.whitelist=lambda *a,**k: (lambda f:f)
    frappe.get_traceback=lambda:'stub'
    monkeypatch.setitem(sys.modules,'frappe',frappe)
    spec=importlib.util.spec_from_file_location('direct_sum_runtime_contract',FILE)
    module=importlib.util.module_from_spec(spec)
    sys.modules[spec.name]=module
    spec.loader.exec_module(module)
    return module,calls

def test_direct_sum_preserves_numeric_value_and_filters(monkeypatch):
    module,calls=load(monkeypatch,123.75)
    value,unavailable=module._metric_value({'doctype_name':'Task','parenttype':'Experience Settings',
        'direct_aggregate':'Sum','direct_value_field':'amount'}, {'status':['=','Open']},'Test')
    assert (value,unavailable)==(123.75,False)
    assert calls[0][1]['filters']=={'status':['=','Open']}
    assert calls[0][1]['fields']==[{'SUM':'amount','as':'value'}]

def test_legacy_workspace_metric_remains_count(monkeypatch):
    module,calls=load(monkeypatch,7)
    value,unavailable=module._metric_value({'doctype_name':'Task','parenttype':'Workspace Presentation',
        'direct_aggregate':'Sum','direct_value_field':'amount'}, {},'Test')
    assert (value,unavailable)==(7,False)
    assert calls[0][1]['fields']==[{'COUNT':'name','as':'value'}]

def test_invalid_sum_field_fails_closed(monkeypatch):
    module,calls=load(monkeypatch,20)
    value,unavailable=module._metric_value({'doctype_name':'Task','parenttype':'Experience Settings',
        'direct_aggregate':'Sum','direct_value_field':'unknown'}, {},'Test')
    assert unavailable is True
    assert calls==[]
