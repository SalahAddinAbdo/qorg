import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def _doctypes():
 for p in ROOT.rglob('*.json'):
  try:d=json.loads(p.read_text(encoding='utf-8'))
  except Exception:continue
  if isinstance(d,dict) and d.get('doctype')=='DocType': yield p,d

def test_field_structure_options_and_dependencies():
 problems=[]
 for p,d in _doctypes():
  fields=[f for f in d.get('fields',[]) if isinstance(f,dict)]; names={f.get('fieldname') for f in fields if f.get('fieldname')}
  for f in fields:
   ft,fn=f.get('fieldtype'),f.get('fieldname')
   if ft in {'Link','Dynamic Link','Table','Table MultiSelect'} and not f.get('options'):problems.append((p,fn,'missing_options'))
   if ft=='Dynamic Link' and f.get('options') not in names:problems.append((p,fn,'dynamic_controller'))
   if ft=='Select' and not f.get('options'):problems.append((p,fn,'empty_select'))
   for prop in ('depends_on','mandatory_depends_on','read_only_depends_on'):
    val=f.get(prop)
    if isinstance(val,str):
     for ref in re.findall(r'doc\.([A-Za-z_][A-Za-z0-9_]*)',val):
      if ref not in names and ref not in {'docstatus','name','owner','creation','modified','modified_by','idx','workflow_state'}:problems.append((p,fn,prop,ref))
 assert not problems, problems

def test_signature_mapping_fieldnames_are_editable_data_not_empty_selects():
 p=ROOT/'qorg/doctype/employee_signature_mapping_row/employee_signature_mapping_row.json';d=json.loads(p.read_text())
 targets={'employee_signature_field','employee_name_field','designation_field','signature_date_field','signature_notes_field','signature_image_field'}
 fields={f['fieldname']:f for f in d['fields'] if f.get('fieldname') in targets}
 assert set(fields)==targets
 assert all(f['fieldtype']=='Data' for f in fields.values())
 assert all('automatic field creation is disabled' in f['description'] for f in fields.values())

def test_metadata_runtime_audit_is_read_only_and_restricted():
 s=(ROOT/'qorg/experience/metadata_audit.py').read_text()
 assert 'frappe.only_for("System Manager")' in s
 assert 'frappe.get_meta' in s and 'missing_link_targets' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s
