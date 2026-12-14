from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
def test_canonical_workflow_field_and_no_duplicate_default():
 p=(ROOT/'experience/attention_providers.py').read_text()
 m=(ROOT/'experience/my_work.py').read_text()
 assert '("custom_current_responsible_user",)' in p
 assert '"workflow_current_user", "owned_workflow_drafts"' not in m
 assert 'filters["docstatus"] = ["<", 2]' in p
 assert 'filters["docstatus"] = 0' in p
 assert 'frappe.get_list(doctype, filters=filters' in p
def test_required_widget_fields_not_hidden():
 d=json.loads((ROOT/'doctype/widget_definition/widget_definition.json').read_text())
 s=(ROOT/'doctype/widget_definition/widget_definition.js').read_text()
 for f in d['fields']:
  if f.get('reqd'):
   assert "'"+f['fieldname']+"'" not in s.split('const advanced = [',1)[1].split('];',1)[0]
def test_settings_tables_full_width():
 d=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
 fields={f['fieldname']:f for f in d['fields']}
 for prefix in ('executive','my_work','preview'):
  for kind in ('actions','metrics','sections'):
   name=f'{prefix}_page_{kind}'
   idx=d['field_order'].index(name)
   assert fields[d['field_order'][idx-1]]['fieldtype'] in ('Section Break','Select')
   assert fields[d['field_order'][idx-2]]['fieldtype']=='Section Break' if fields[d['field_order'][idx-1]]['fieldtype']=='Select' else True
