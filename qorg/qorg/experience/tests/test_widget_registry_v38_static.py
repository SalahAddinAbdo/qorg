import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_widget_metadata_and_profile_override_exist():
 for slug,name in (("widget_definition","Widget Definition"),("widget_profile_row","Widget Profile Row")):
  d=json.loads((ROOT/f"qorg/doctype/{slug}/{slug}.json").read_text());assert d["name"]==name and d["module"]=="QOrg"
 profile=json.loads((ROOT/"qorg/doctype/experience_profile/experience_profile.json").read_text());assert "widgets" in profile["field_order"]
def test_unified_contract_covers_plan_fields_and_states():
 s=(ROOT/"qorg/experience/widget_registry.py").read_text()
 for token in ("widget_key","type","provider","placement","visibility","interaction","refresh","states","definition","loading","ready","empty","stale","restricted","error","last_success_at","restriction_reason","error_code","retryable"):
  assert token in s
 assert 'CONTRACT_VERSION="widget-contract-v1"' in s and "frappe.get_all(" not in s
def test_primary_surfaces_expose_registry_and_state_envelopes():
 for file in ("home_service.py","executive_brief.py","document_experience.py"):
  s=(ROOT/f"qorg/experience/{file}").read_text();assert '"widget_registry"' in s and '"widget_states"' in s
