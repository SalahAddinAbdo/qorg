import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_runtime_regressions_are_fixed():
    posting = (ROOT / "payroll_workforce_allocation/posting.py").read_text()
    tree = ast.parse(posting)
    imported = {
        alias.asname or alias.name
        for node in ast.walk(tree)
        if isinstance(node, (ast.Import, ast.ImportFrom))
        for alias in node.names
    }
    assert "get_company_effective_setting" in imported

    service = (ROOT / "doctype/service_allowance_accrual/service_allowance_accrual.py").read_text()
    function = next(
        node for node in ast.parse(service).body
        if isinstance(node, ast.FunctionDef) and node.name == "create_draft_journal_entry"
    )
    assert not any(isinstance(node, ast.Name) and node.id == "self" for node in ast.walk(function))
    assert "doc.cost_distributions" in service


def test_every_company_settings_patch_is_idempotent_and_registered():
    source = (ROOT / "patches/v6_3/ensure_company_feature_settings.py").read_text()
    ast.parse(source)
    assert 'frappe.db.exists("Company Feature Settings", {"company": company})' in source
    assert 'doc.insert()' in source
    patches = (ROOT.parent / "patches.txt").read_text()
    assert "qorg.qorg.patches.v6_3.ensure_company_feature_settings" in patches


def test_disabled_company_settings_fall_back_to_global():
    source = (ROOT / "enterprise_foundation/effective_settings.py").read_text()
    ast.parse(source)
    assert '{"company": company, "enabled": 1}' in source


def test_organizational_settings_workspace_is_present():
    path = ROOT / "workspace/organizational_settings/organizational_settings.json"
    assert path.exists()
    source = path.read_text()
    assert '"name": "Organizational Settings"' in source
    assert '"link_to": "Company Feature Settings"' in source
