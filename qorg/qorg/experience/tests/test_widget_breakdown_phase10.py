"""Phase 10: authorized breakdown endpoint and client interaction guards."""
import importlib.util
import sys
import types
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[2]
FILE=ROOT/'experience/widget_multi_sources.py'
spec=importlib.util.spec_from_file_location('widget_multi_sources_phase10',FILE)
mod=importlib.util.module_from_spec(spec)
sys.modules[spec.name]=mod
spec.loader.exec_module(mod)


def test_duplicate_filter_fields_rejected():
    with pytest.raises(ValueError):
        mod.parse_sources([{'doctype':'Task','filters':[
            {'field':'status','operator':'=','value':'Open'},
            {'field':'status','operator':'!=','value':'Closed'}]},
            {'doctype':'ToDo'}])


def test_authorized_saved_row_re_resolved(monkeypatch):
    frappe=types.ModuleType('frappe')
    frappe.PermissionError=PermissionError
    frappe.ValidationError=ValueError
    frappe.throw=lambda message,exc: (_ for _ in ()).throw(exc(message))
    frappe.has_permission=lambda *args:True
    monkeypatch.setitem(sys.modules,'frappe',frappe)
    package=types.ModuleType('qorg.qorg.experience.page_presentation')
    package.build_page_presentation=lambda page,company=None:{'company':company,'page_items':[
        {'row_id':'r1','label':'Combined','value':10,'widget_definition':'multi',
         'breakdown':[{'doctype':'Task','value':3,'filters':[['status','=','Open']]},
                      {'doctype':'ToDo','value':7,'filters':[['status','=','Open']]}]}]}
    monkeypatch.setitem(sys.modules,'qorg.qorg.experience.page_presentation',package)
    result=mod.get_page_breakdown('executive-brief','r1','Test Company')
    assert result['value']==10
    assert result['sources'][0]['filters']=={'status':['=','Open']}
    assert result['company']=='Test Company'
    with pytest.raises(PermissionError):mod.get_page_breakdown('executive-brief','unknown')


def test_unauthorized_source_rejected(monkeypatch):
    frappe=types.ModuleType('frappe')
    frappe.PermissionError=PermissionError
    frappe.ValidationError=ValueError
    frappe.throw=lambda message,exc: (_ for _ in ()).throw(exc(message))
    frappe.has_permission=lambda doctype,*args:False
    monkeypatch.setitem(sys.modules,'frappe',frappe)
    package=types.ModuleType('qorg.qorg.experience.page_presentation')
    package.build_page_presentation=lambda page,company=None:{'page_items':[
        {'row_id':'r1','widget_definition':'multi','breakdown':[{'doctype':'Task','value':2,'filters':[]}]}]}
    monkeypatch.setitem(sys.modules,'qorg.qorg.experience.page_presentation',package)
    with pytest.raises(PermissionError):mod.get_page_breakdown('my-work-center','r1')


def test_ui_requests_server_revalidation_not_client_breakdown():
    js=(ROOT/'../public/js/experience_page_components.js').read_text()
    assert 'get_page_metric_breakdown' in js
    assert "args: {page, row_id: item.row_id, company: company || null}" in js
    assert "result.sources.forEach(source =>" in js
    assert "frappe.route_options = {...source.filters};" in js
    assert js.count("showBreakdown(root, item, page, response.company)")==2
    assert 'item.breakdown.forEach' not in js


def test_whitelisted_page_endpoint_is_present():
    py=(ROOT/'experience/page_presentation.py').read_text()
    assert '@frappe.whitelist()\ndef get_page_metric_breakdown(page, row_id, company=None):' in py
    assert 'return get_page_breakdown(page, row_id, company=company)' in py
