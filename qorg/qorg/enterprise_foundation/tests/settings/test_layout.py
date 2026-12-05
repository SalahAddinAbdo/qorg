import json,re
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
SETTINGS=("company_feature_settings","budget_control_settings","travel_settings","fleet_settings","accountability_settings","task_management_settings","feature_control_center","q_org_design_system_settings","employee_signature_configuration")
def test_all_dependencies_reference_existing_fields_and_tables_are_full_width():
 for name in SETTINGS:
  d=json.loads((ROOT/f"doctype/{name}/{name}.json").read_text()); fields=d["fields"]; names={f["fieldname"] for f in fields}
  assert d["field_order"]==[f["fieldname"] for f in fields]
  for i,f in enumerate(fields):
   for prop in ("depends_on","mandatory_depends_on","read_only_depends_on"):
    for ref in re.findall(r"doc\.([A-Za-z0-9_]+)",f.get(prop,"") or ""): assert ref in names,(name,f["fieldname"],prop,ref)
   if f["fieldtype"]=="Table":
    preceding=[]
    for prior in reversed(fields[:i]):
     if prior["fieldtype"] in ("Section Break","Tab Break"):break
     preceding.append(prior["fieldtype"])
    assert "Column Break" not in preceding,(name,f["fieldname"])
def test_removed_fields_have_no_runtime_references():
 removed=("default_payroll_liability_rule","allow_off_site_checkin","review_off_site_checkin","home_screen_shortcut")
 allowed=("test_s06.py","test_s08.py","test_layout.py")
 for p in ROOT.rglob("*.py"):
  if p.name in allowed:continue
  source=p.read_text()
  for fieldname in removed:assert fieldname not in source,(p,fieldname)
def test_company_and_signature_query_filters_exist():
 c=(ROOT/"doctype/company_feature_settings/company_feature_settings.js").read_text();s=(ROOT/"doctype/employee_signature_configuration/employee_signature_configuration.js").read_text()
 assert "frm.set_query" in c and "company: frm.doc.company" in c
 assert 'frm.set_query("print_format"' in s and "doc_type: frm.doc.document_type" in s
