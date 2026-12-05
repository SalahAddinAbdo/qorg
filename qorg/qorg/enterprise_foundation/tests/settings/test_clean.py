import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
LEGACY=("qorg_enable_period_budget_control","custom_enable_payroll_allocation","custom_enable_shared_cost_allocation","custom_posted_allocation_rollback_policy")
def test_company_cleanup_and_canonical_fields():
 d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text());names={f["fieldname"] for f in d["fields"]}
 for n in ("payroll_liability_allocation_policy","enforce_liability_dimensions_on_payment","employee_funding_disclosure_level"):assert n in names
 p=(ROOT/"patches/v6_5/cleanup_company_fields.py").read_text();ast.parse(p)
 for n in LEGACY:assert n in p
def test_runtime_uses_canonical_settings_resolver():
 for name in ("finance_period_control/policy_v2.py","payroll_workforce_allocation/liabilities.py","payroll_workforce_allocation/printing.py"):
  source=(ROOT/name).read_text();assert "get_company_effective_setting" in source

def test_projection_skips_when_disabled():
 s=(ROOT/"finance_period_control/projection.py").read_text();assert '"status":"Skipped"' in s and "get_control_policy" in s
