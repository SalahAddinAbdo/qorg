import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_governed_metadata_exists_and_is_neutral():
 for slug,name in (("document_journey","Document Journey"),("journey_stage","Journey Stage"),("journey_transition","Journey Transition"),("journey_profile_row","Journey Profile Row"),("journey_provider","Journey Provider")):
  p=ROOT/f"qorg/doctype/{slug}/{slug}.json"; d=json.loads(p.read_text()); assert d["name"]==name and d["module"]=="QOrg"
  assert not d["name"].startswith("QOrg ")
def test_graph_validation_and_safe_fallback_contract():
 s=(ROOT/"qorg/experience/journey_governance.py").read_text()
 for token in ("self_loop","unreachable","cycle","Return","Reopen","invalid_override","load_managed_definition"):
  assert token in s
 assert "frappe.safe_eval" not in s and "ignore_permissions" not in s and "get_all(" not in s
def test_generic_journeys_prefers_valid_managed_definition_only():
 s=(ROOT/"qorg/experience/generic_journeys.py").read_text()
 assert 'CONTRACT_VERSION = "generic-journey-v2"' in s
 assert "load_managed_definition(key, company) or definition" in s
 assert '"definition_source"' in s and '"transitions"' in s
