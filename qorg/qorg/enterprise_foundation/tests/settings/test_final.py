import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_signature_api_accepts_print_format_context():
 s=(ROOT/"api/signatures.py").read_text();ast.parse(s)
 assert "def get_signature_dialog_context(doctype, document_name, mapping_key, print_format=None)" in s
 assert "print_format=print_format" in s
def test_workflow_schema_validation_accepts_all_active_scoped_mappings():
 s=(ROOT/"workflow/provisioning.py").read_text();ast.parse(s)
 assert 'filters={"enabled": 1, "document_type": doctype}' in s
 assert "resolve_signature_configuration" not in s
def test_workspace_has_five_plan_layers():
 d=json.loads((ROOT/"workspace/organizational_settings/organizational_settings.json").read_text())
 cards=[x["label"] for x in d["links"] if x.get("type")=="Card Break"]
 assert cards==["Global Settings","Company Settings","Policies and Rules","Operational Overrides","Technical Administration"]
