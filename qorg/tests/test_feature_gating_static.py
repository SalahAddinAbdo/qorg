import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
APP = ROOT / "qorg"

def test_feature_gate_schema_and_defaults():
    data=json.loads((ROOT/"qorg/doctype/company_feature_settings/company_feature_settings.json").read_text())
    fields={f["fieldname"]:f for f in data["fields"]}
    for name in ("enable_inventory_acceptance_controls","enable_asset_custody_controls","enable_transaction_cost_distribution","enable_project_results_framework","enable_extended_employee_lifecycle"):
        assert fields[name]["default"] == "0"

def test_gated_python_compiles():
    paths=[APP/"enterprise_foundation/feature_gates.py",APP/"patches/v6_6/migrate_company_feature_gates.py",APP/"cost_distribution/adapters/purchase_invoice.py",APP/"cost_distribution/adapters/expense_claim.py",APP/"inventory_asset_custody/inspection_control.py",APP/"inventory_asset_custody/asset_control.py",APP/"recruitment_extensions/events.py"]
    for path in paths: ast.parse(path.read_text())

def test_hooks_keep_static_registration_without_data_migration():
    hooks=(ROOT/"hooks.py").read_text()
    assert "migrate_company_feature_gates" not in hooks
    assert "inspection_control.validate_inspection" in hooks


def test_all_cost_distribution_lifecycle_entrypoints_are_gated():
    tree=ast.parse((APP/"cost_distribution/adapters/common.py").read_text())
    names={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    for name in ("before_validate","before_submit","on_submit","on_cancel"):
        assert "enable_transaction_cost_distribution" in ast.unparse(names[name])

def test_inventory_whitelisted_actions_are_gated():
    tree=ast.parse((APP/"inventory_asset_custody/inspection_control.py").read_text())
    names={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    for name in ("make_release_stock_entry","make_return_purchase_receipt","mark_replacement_required"):
        assert "enable_inventory_acceptance_controls" in ast.unparse(names[name])

def test_recruitment_hook_entrypoints_are_gated():
    tree=ast.parse((APP/"recruitment_extensions/events.py").read_text())
    names={n.name:n for n in tree.body if isinstance(n,ast.FunctionDef)}
    for name in ("opening_validate","applicant_validate","interview_type_validate","feedback_validate","interview_validate","offer_before_validate","appointment_validate","employee_validate","onboarding_validate"):
        assert "enable_extended_employee_lifecycle" in ast.unparse(names[name])

def test_contract_currency_uses_standard_document_currency():
    source=(APP/"procurement_contracting/standard_guards.py").read_text()
    assert 'doc.currency!=c.qorg_currency' in source
    assert 'doc.qorg_currency!=c.qorg_currency' not in source


def test_procurement_master_gate_resolves_use_global():
    source=(APP/"enterprise_foundation/feature_gates.py").read_text()
    assert 'is_company_setting_enabled' in source
    assert 'global_doctype="Buying Settings"' in source
    assert 'global_fieldname="qorg_enable_extended_procurement"' in source



def test_feature_gate_data_migration_uses_post_model_sync_patch():
    patches=(ROOT/"patches.txt").read_text()
    assert "[post_model_sync]" in patches
    assert "qorg.qorg.patches.v6_6.migrate_company_feature_gates" in patches
    source=(APP/"patches/v6_6/migrate_company_feature_gates.py").read_text()
    assert "def execute():" in source
    assert 'if not meta.has_field("company")' in source
    hooks=(ROOT/"hooks.py").read_text()
    assert "feature_gate_migration.migrate_company_feature_gates" not in hooks
