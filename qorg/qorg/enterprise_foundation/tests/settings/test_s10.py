import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_company_settings_own_only_company_grant_policy():
 d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text());f={x["fieldname"]:x for x in d["fields"]}
 for n in ("enable_grants_controls","require_funding_agreement","require_budget_line","default_funding_agreement_behavior"):assert n in f
 assert f["default_funding_agreement_behavior"]["default"]=="Explicit Only"
def test_grant_resolver_validates_company_project_dates_and_ambiguity():
 s=(ROOT/"project_management/grant_settings.py").read_text();ast.parse(s)
 for token in ("doc.company != company","doc.project != project","Multiple eligible Funding Agreements","validate_budget_line","project_company=frappe.db.get_value"):assert token in s
def test_project_validation_uses_existing_funding_child_table():
 s=(ROOT/"project_management/grant_events.py").read_text();ast.parse(s)
 assert 'doc.get("custom_funding_sources")' in s and "Approved" in s and "Partially Approved" in s
 hooks=(ROOT.parent/"hooks.py").read_text();assert "validate_project_grants" in hooks
def test_workspace_links_to_operational_project_masters():
 d=json.loads((ROOT/"workspace/organizational_settings/organizational_settings.json").read_text());links={x.get("link_to") for x in d["links"]}
 for n in ("Projects Settings","Funding Agreement","Budget Line","Budget Period"):assert n in links
