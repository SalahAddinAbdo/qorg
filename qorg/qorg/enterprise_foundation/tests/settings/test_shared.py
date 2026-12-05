import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
LEGACY=("custom_enable_shared_cost_allocation","custom_shared_cost_default_cost_center","custom_indirect_cost_expense_account","custom_indirect_cost_recovery_account","custom_payroll_account_group","custom_require_allocation_before_project_closeout","custom_allow_post_closeout_adjustment")
def test_shared_company_provisioning_is_disabled():
 s=(ROOT/"shared_cost_allocation/provisioning.py").read_text();ast.parse(s)
 assert 'if k != "Company"' in s
def test_shared_runtime_uses_canonical_company_settings():
 for name in ("shared_cost_allocation/api.py","shared_cost_allocation/engine.py","shared_cost_allocation/closeout.py"):
  s=(ROOT/name).read_text();assert "get_company_effective_setting" in s
  assert 'get_cached_value("Company",company,"custom_' not in s
  assert 'get_cached_value("Company",rule.company,"custom_' not in s
  assert 'db.get_value("Company",company,["default_currency","custom_' not in s
def test_finalize_patch_removes_all_shared_company_fields():
 s=(ROOT/"patches/v6_6/finalize_shared_settings.py").read_text();ast.parse(s)
 for field in LEGACY:assert field in s
def test_canonical_shared_fields_exist():
 d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text());names={f["fieldname"] for f in d["fields"]}
 for field in ("payroll_account_group","require_allocation_before_project_closeout","allow_post_closeout_adjustment"):assert field in names
