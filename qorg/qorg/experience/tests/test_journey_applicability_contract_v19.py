import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_schema_and_controller():
    main=json.loads((ROOT/'doctype/document_journey/document_journey.json').read_text())
    child=json.loads((ROOT/'doctype/journey_applicability_rule/journey_applicability_rule.json').read_text())
    assert child['istable']==1 and child['module']=='QOrg'
    assert main['field_order']==[f['fieldname'] for f in main['fields']]
    assert child['field_order']==[f['fieldname'] for f in child['fields']]
    assert any(f.get('options')=='Journey Applicability Rule' for f in main['fields'])
    assert sum(int(f.get('columns') or 0) for f in child['fields'] if f.get('in_list_view'))<=8
    assert (ROOT/'doctype/journey_applicability_rule/journey_applicability_rule.py').exists()
    js=(ROOT/'doctype/document_journey/document_journey.js').read_text()
    assert 'frappe.ui.form.on("Journey Applicability Rule"' in js
    assert 'frappe.model.with_doctype' in js

def test_applicability_consumed_by_generic_journeys():
    generic=(ROOT/'experience/generic_journeys.py').read_text()
    governance=(ROOT/'experience/journey_governance.py').read_text()
    controller=(ROOT/'doctype/document_journey/document_journey.py').read_text()
    assert 'evaluate_applicability(doc, definition)' in generic
    assert 'if applicability["status"] == "not_applicable"' in generic
    assert '"applicability_rules"' in governance
    assert 'validate_applicability_rules(self)' in controller
    assert '"applicability_rules"' in controller


def test_dynamic_native_values_and_no_new_fields_in_batch2():
    js=(ROOT/'doctype/document_journey/document_journey.js').read_text()
    assert 'frappe.ui.form.make_control' in js
    assert 'frappe.db.get_link_options' in js
    assert 'MultiSelectList' in js
    assert 'field.options || ""' in js
    assert 'items.is_fixed_asset' in js
    assert 'items.item_code' in js
    child=json.loads((ROOT/'doctype/journey_applicability_rule/journey_applicability_rule.json').read_text())
    assert len([f for f in child['fields'] if f['fieldtype'] not in ('Section Break','Column Break')]) == 4
