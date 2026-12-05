import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_budget_period_fallback_is_after_rule_engine_and_validated():
 s=(ROOT/"finance_period_control/service.py").read_text();ast.parse(s)
 assert s.index("rule=_rule_period") < s.index('get_company_effective_setting("default_budget_period_rule", company)')
 assert "scope_ok" in s and "FallbackRule:" in s

def test_budget_actual_rules_are_table_driven_without_child_link_fallback():
 s=(ROOT/"finance_period_control/account_policy.py").read_text();ast.parse(s)
 assert 'default_budget_actual_rule' not in s
 d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text())
 assert "default_budget_actual_rule" not in {f["fieldname"] for f in d["fields"]}

def test_procurement_fallback_preserves_policy_matching_constraints():
 s=(ROOT/"procurement_contracting/material_request.py").read_text();ast.parse(s)
 assert "except PolicyResolutionError" in s
 assert 'get_company_effective_setting("default_procurement_policy", doc.company)' in s
 assert "fallback_rule.matches(context)" in s

def test_finance_and_procurement_fallback_descriptions_are_specific():
 d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text());fields={f["fieldname"]:f for f in d["fields"]}
 for name in ("default_budget_period_rule","default_procurement_policy"):
  assert "Fallback" in fields[name].get("description","")
