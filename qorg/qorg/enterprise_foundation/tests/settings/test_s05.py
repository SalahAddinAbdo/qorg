import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_shared_cost_api_uses_canonical_settings():
    s=(ROOT/"shared_cost_allocation/api.py").read_text(); ast.parse(s)
    assert "get_company_effective_setting" in s
    assert 'get_cached_value("Company",doc.company,"custom_shared_cost_default_cost_center")' not in s

def test_budget_control_layout_is_domain_grouped():
    d=json.loads((ROOT/"doctype/budget_control_settings/budget_control_settings.json").read_text())
    order=d["field_order"]
    for name in ("general_tab","alerts_tab","actual_recognition_tab","diagnostics_tab"):
        assert name in order
    assert len(order)==len(set(order))

def test_fallback_rule_links_are_explicitly_documented():
    d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text())
    fields={f["fieldname"]:f for f in d["fields"]}
    for name in ("default_budget_period_rule","default_shared_cost_rule","default_procurement_policy"):
        assert "fallback" in fields[name].get("description","").lower()

def test_system_manager_workspace_and_audit_are_configured():
    workspace=json.loads((ROOT/"workspace/organizational_settings/organizational_settings.json").read_text())
    assert {r["role"] for r in workspace["roles"]}=={"System Manager"}
    audit=(ROOT/"enterprise_foundation/settings_audit.py").read_text(); ast.parse(audit)
    assert "invalid_company_links" in audit
