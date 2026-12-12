import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[1] / 'journey_applicability.py'


def module():
    fields = {'material_request_type': SimpleNamespace(fieldtype='Select',options='Purchase\nMaterial Issue'),
              'estimated_cost':SimpleNamespace(fieldtype='Currency',options=None),
              'company':SimpleNamespace(fieldtype='Link',options='Company')}
    fake = SimpleNamespace(get_meta=lambda dt: SimpleNamespace(get_field=lambda name:fields.get(name)),
                           db=SimpleNamespace(exists=lambda dt,name: name in ('Company A','Company B')),
                           throw=lambda message: (_ for _ in ()).throw(ValueError(message)))
    fake.__dict__['_'] = lambda value:value
    old=sys.modules.get('frappe');sys.modules['frappe']=fake
    try:
        spec=importlib.util.spec_from_file_location('isolated_applicability',SRC)
        mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    finally:
        if old is None:sys.modules.pop('frappe',None)
        else:sys.modules['frappe']=old
    mod.frappe=fake
    return mod


class Doc(dict):
    doctype='Material Request'
    def __getattr__(self, key):
        try: return self[key]
        except KeyError: raise AttributeError(key)


def rule(field,op,value):return {'source_field':field,'operator':op,'expected_value':value}


def test_all_and_any_and_missing_values():
    m=module();doc=Doc(material_request_type='Purchase',estimated_cost=500)
    definition={'root_doctype':'Material Request','applicability_mode':'All','applicability_rules':[rule('material_request_type','Equals','Purchase'),rule('estimated_cost','Greater Than',100)]}
    assert m.evaluate_applicability(doc,definition)['status']=='applicable'
    definition['applicability_rules'][1]['expected_value']='600'
    assert m.evaluate_applicability(doc,definition)['status']=='not_applicable'
    definition['applicability_mode']='Any'
    assert m.evaluate_applicability(doc,definition)['status']=='applicable'
    del doc['estimated_cost'];definition['applicability_mode']='All'
    assert m.evaluate_applicability(doc,definition)['status']=='candidate'


def test_unconfigured_and_downstream_are_candidates():
    m=module();doc=Doc(material_request_type='Purchase')
    assert m.evaluate_applicability(doc,{})['status']=='candidate'
    doc.doctype='Purchase Order'
    import types
    sys.modules['qorg.qorg.experience.journey_verified_links'] = types.SimpleNamespace(resolve_verified_chain=lambda doc, stages: {})
    try:
        assert m.evaluate_applicability(doc,{'root_doctype':'Material Request','applicability_rules':[rule('material_request_type','Equals','Purchase')]})['status']=='candidate'
    finally:
        sys.modules.pop('qorg.qorg.experience.journey_verified_links', None)


def test_invalid_fields_and_values_are_rejected():
    m=module();doc=Doc(reference_document_type='Material Request',applicability_mode='All',applicability_rules=[SimpleNamespace(source_field='bad_field',operator='Equals',expected_value='x')])
    try:m.validate_applicability_rules(doc);assert False
    except ValueError:pass
    doc['applicability_rules']=[SimpleNamespace(source_field='material_request_type',operator='Equals',expected_value='Unknown')]
    try:m.validate_applicability_rules(doc);assert False
    except ValueError:pass
