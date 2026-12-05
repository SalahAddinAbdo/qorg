import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_feature_center_outputs_are_read_only_and_resolver_is_canonical():
 d=json.loads((ROOT/"doctype/feature_control_center/feature_control_center.json").read_text());f={x["fieldname"]:x for x in d["fields"]}
 for n in ("configuration_version","last_synchronized_on","pending_change_count","model_count","interface_count","active_policy_count","last_preview","last_apply_summary","applied_configuration"):assert f[n].get("read_only")==1
 s=(ROOT/"enterprise_foundation/features.py").read_text();ast.parse(s);assert "def is_feature_enabled(company: str | None, feature_key: str)" in s
def test_design_domains_are_clear_and_schema_is_preserved():
 d=json.loads((ROOT/"doctype/q_org_design_system_settings/q_org_design_system_settings.json").read_text());tabs={x["label"] for x in d["fields"] if x["fieldtype"]=="Tab Break"}
 for n in ("Branding and Global","Desk Appearance","Web and Portal","Typography and Accessibility"):assert n in tabs
 assert len(d["fields"])==342 and d["name"]=="Q Org Design System Settings"
def test_visible_design_source_is_neutral_and_workspace_links_exist():
 s=(ROOT/"people_and_opportunities/web_form_design.py").read_text();assert '"design_source": "Design System Settings"' in s
 w=json.loads((ROOT/"workspace/organizational_settings/organizational_settings.json").read_text());links={x.get("link_to") for x in w["links"]};assert "Feature Control Center" in links and "Q Org Design System Settings" in links
