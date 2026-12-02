import ast
from pathlib import Path
ROOT = Path(__file__).parents[3]


def test_hooks_are_additive_and_complete():
    hooks=(ROOT/"hooks.py").read_text()
    for token in ("employee_time_permission.js", "permissions.query_condition", "permissions.has_permission", "schedule.allocate_balances", "provisioning.after_migrate"):
        assert token in hooks
    assert hooks.rfind("_qorg_final_layout_reconciliation") > hooks.rfind("provisioning.after_migrate")


def test_owned_responsibility_fields_are_in_standard_json():
    text=(ROOT/"qorg/doctype/employee_time_permission/employee_time_permission.json").read_text()
    assert '"custom": 0' in text
    assert '"custom_current_responsible_user"' in text
    assert '"custom_previous_responsible_user"' in text


def test_payroll_deduction_sign_and_type():
    text=(ROOT/"qorg/employee_mobility/actions.py").read_text()
    assert '"amount": abs(amount)' in text
    assert '"type": "Deduction"' in text
    assert '"amount": -abs(amount)' not in text


def test_all_python_parses():
    for path in ROOT.rglob("*.py"):
        ast.parse(path.read_text())
