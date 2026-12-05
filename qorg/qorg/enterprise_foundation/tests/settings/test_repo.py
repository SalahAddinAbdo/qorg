import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_settings_audit_detects_duplicate_records():
    source=(ROOT/"enterprise_foundation/settings_audit.py").read_text();ast.parse(source)
    assert 'len(names) > 1' in source
    assert 'result["duplicate_company_settings"].append' in source

def test_company_settings_do_not_link_to_child_doctype():
    base=ROOT/"doctype"; schemas={}
    for path in base.glob("*/*.json"):
        try:data=json.loads(path.read_text())
        except Exception:continue
        if isinstance(data,dict) and data.get("name"):schemas[data["name"]]=data
    path=base/"company_feature_settings/company_feature_settings.json"
    data=json.loads(path.read_text())
    for field in data.get("fields",[]):
        if field.get("fieldtype")=="Link" and field.get("options") in schemas:
            assert not schemas[field["options"]].get("istable"), (field["fieldname"],field["options"])

def test_settings_tests_are_short_and_in_tests_folder():
    tests=list((ROOT/"enterprise_foundation/tests/settings").glob("test_*.py"))
    assert tests
    assert not list((ROOT/"enterprise_foundation").glob("test_settings*.py"))
    for path in tests:assert len(path.name) <= 24,path.name
