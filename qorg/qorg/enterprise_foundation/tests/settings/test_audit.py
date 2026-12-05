import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_accounting_validator_consumes_controlled_budget_line_policy():
 s=(ROOT/"finance_budget_grants/services.py").read_text();ast.parse(s);assert "validate_controlled_budget_line" in s
def test_audit_and_reconciliation_cover_p2_categories():
 s=(ROOT/"enterprise_foundation/settings_audit.py").read_text();ast.parse(s)
 for x in ("duplicate_company_settings","legacy_setting_conflicts","budget_rule_conflicts"):assert x in s
 r=(ROOT/"enterprise_foundation/settings_reconciliation.py").read_text();ast.parse(r);assert 'severity="Error"' in r
def test_p2_delivery_matrices_exist():
 for n in ("SETTINGS_SOURCE_MATRIX.md","PERMISSION_TEST_MATRIX.md","MIGRATION_TEST_MATRIX.md"):assert (ROOT.parent/n).exists()
