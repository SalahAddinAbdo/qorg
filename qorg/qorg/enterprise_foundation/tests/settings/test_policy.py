import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_finance_policy_public_api_and_hook_target_exist():
    path = ROOT / "finance_period_control/policy_v2.py"
    source = path.read_text()
    tree = ast.parse(source)
    names = {node.name for node in tree.body if isinstance(node, ast.FunctionDef)}
    for name in ("policy", "check_period_flags", "evaluate", "validate_document"):
        assert name in names
    hooks = (ROOT.parent / "hooks.py").read_text()
    assert "qorg.qorg.finance_period_control.policy_v2.validate_document" in hooks


def test_finance_policy_uses_canonical_company_settings():
    source = (ROOT / "finance_period_control/policy_v2.py").read_text()
    assert 'get_company_effective_setting(' in source
    assert 'frappe.db.get_value("Company",company,"qorg_enable_period_budget_control")' not in source
    assert 'frappe.db.get_value("Company",company,"qorg_commitment_control_action")' not in source
