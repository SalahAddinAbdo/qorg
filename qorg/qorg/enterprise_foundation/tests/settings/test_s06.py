import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_payroll_policy_resolver_uses_safe_fallback_and_rejects_ties():
    s=(ROOT/"payroll_workforce_allocation/component_policy.py").read_text(); ast.parse(s)
    assert 'get_company_effective_setting("default_payroll_cost_policy", company)' in s
    assert "Conflicting Payroll Cost Policies" in s
    assert 'policy.status != "Active"' in s

def test_distribution_profile_resolver_uses_fallback_after_matching_engine():
    s=(ROOT/"cost_distribution/resolver.py").read_text(); ast.parse(s)
    assert s.index("if matches:") < s.index('get_company_effective_setting("default_cost_distribution_profile", company)')
    assert 'profile.status != "Active"' in s
    assert "profile.transaction_types" in s

def test_invalid_child_rule_link_is_removed():
    d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text())
    fields={f["fieldname"]:f for f in d["fields"]}
    assert "default_payroll_liability_rule" not in fields

def test_audit_reports_retired_compatibility_values():
    s=(ROOT/"enterprise_foundation/settings_audit.py").read_text(); ast.parse(s)
    assert "inactive_compatibility_values" in s
