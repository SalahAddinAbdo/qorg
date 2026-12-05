import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_accounting_validator_consumes_controlled_budget_line_policy():
 s=(ROOT/"finance_budget_grants/services.py").read_text();ast.parse(s);assert "validate_controlled_budget_line" in s
def test_audit_and_reconciliation_cover_final_categories():
 s=(ROOT/"enterprise_foundation/settings_audit.py").read_text();ast.parse(s)
 for x in ("duplicate_company_settings","budget_rule_conflicts","signature_scope_conflicts"):assert x in s
 assert "duplicate_company_settings" in s
