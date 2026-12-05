import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_signature_scope_fields_and_overlap_validation():
 d=json.loads((ROOT/"doctype/employee_signature_configuration/employee_signature_configuration.json").read_text());f={x["fieldname"]:x for x in d["fields"]}
 for n in ("company","print_format","priority","effective_from","effective_to"):assert n in f
 s=(ROOT/"signatures/provisioning.py").read_text();ast.parse(s);assert "same scope and priority overlaps" in s and "Effective From cannot be after" in s
def test_printing_sources_remain_standard_and_rule_driven():
 s=(ROOT/"project_management/print_settings_integration.py").read_text();assert '"Print Settings"' in s and '"Managed Print Format Rule"' in s
def test_workspace_links_print_and_signature_settings():
 d=json.loads((ROOT/"workspace/organizational_settings/organizational_settings.json").read_text());links={x.get("link_to") for x in d["links"]}
 for n in ("Print Settings","Managed Print Format Rule","Employee Signature Configuration"):assert n in links
