import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

SRC=Path(__file__).resolve().parents[1]/'journey_applicability.py'

class Row(dict):
    def get(self, key, default=None): return super().get(key, default)

class Doc(dict):
    doctype='Material Request'
    def get(self, key, default=None): return super().get(key, default)

def load():
    fields={'status':SimpleNamespace(fieldtype='Select',options='Draft\nPending\nApproved'),
            'custom_procurement_method':SimpleNamespace(fieldtype='Link',options='Procurement Method')}
    fake=SimpleNamespace(
        get_meta=lambda dt:SimpleNamespace(get_field=lambda field:fields.get(field)),
        db=SimpleNamespace(exists=lambda *a:True,get_value=lambda dt,name,field: {'ITEM-A':1,'ITEM-B':0}.get(name)),
        has_permission=lambda dt,permission,name=None: name!='ITEM-DENIED',
        get_doc=lambda *args:None,
        throw=lambda message: (_ for _ in ()).throw(ValueError(message)),
        _=lambda x:x)
    prior=sys.modules.get('frappe');sys.modules['frappe']=fake
    try:
        spec=importlib.util.spec_from_file_location('applicability_batch2',SRC)
        module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    finally:
        if prior is None:sys.modules.pop('frappe',None)
        else:sys.modules['frappe']=prior
    module.frappe=fake
    return module

def test_status_options_and_procurement_policy_field():
    m=load();doc=Doc(status='Approved',custom_procurement_method='Direct')
    d={'root_doctype':'Material Request','applicability_rules':[{'source_field':'status','operator':'Equals','expected_value':'Approved'}]}
    assert m.evaluate_applicability(doc,d)['status']=='applicable'
    d['applicability_rules']=[{'source_field':'custom_procurement_method','operator':'Equals','expected_value':'Direct'}]
    assert m.evaluate_applicability(doc,d)['status']=='applicable'

def test_asset_item_rule_and_unknown_permissions():
    m=load();doc=Doc(items=[Row(item_code='ITEM-A'),Row(item_code='ITEM-B')])
    d={'root_doctype':'Material Request','applicability_rules':[{'source_field':'items.is_fixed_asset','operator':'Equals','expected_value':'1'}]}
    assert m.evaluate_applicability(doc,d)['status']=='applicable'
    doc['items']=[Row(item_code='ITEM-B')]
    assert m.evaluate_applicability(doc,d)['status']=='not_applicable'
    doc['items']=[Row(item_code='ITEM-DENIED')]
    assert m.evaluate_applicability(doc,d)['status']=='candidate'

def test_item_code_in_operator():
    m=load();doc=Doc(items=[Row(item_code='ITEM-A')])
    d={'root_doctype':'Material Request','applicability_rules':[{'source_field':'items.item_code','operator':'In','expected_value':'ITEM-A,ITEM-B'}]}
    assert m.evaluate_applicability(doc,d)['status']=='applicable'
