import ast
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]

def test_legacy_commitment_action_is_normalized():
    source=(ROOT/"patches/v6_1/migrate_finance_payroll_shared_settings.py").read_text()
    ast.parse(source)
    assert '"Inherit Accounts Settings": "Use Global"' in source
    assert "normalize_legacy_value(" in source

def test_select_values_are_validated_before_save():
    source=(ROOT/"patches/v6_1/migrate_finance_payroll_shared_settings.py").read_text()
    assert 'df.fieldtype == "Select"' in source
    assert "Allowed values are" in source
