import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_company_settings_have_canonical_finance_payroll_shared_fields():
    data=json.loads((ROOT/'doctype/company_feature_settings/company_feature_settings.json').read_text())
    fields={f['fieldname']:f for f in data['fields']}
    expected={
        'budget_period_basis':'Select',
        'commitment_control_action':'Select',
        'require_full_payroll_allocation':'Check',
        'payroll_allocation_clearing_account':'Link',
        'payroll_allocation_rounding_account':'Link',
        'shared_cost_default_cost_center':'Link',
        'indirect_cost_expense_account':'Link',
        'indirect_cost_recovery_account':'Link',
    }
    for name,fieldtype in expected.items(): assert fields[name]['fieldtype']==fieldtype

def test_consumers_use_canonical_helper_with_legacy_fallback():
    paths=[
        'finance_period_control/policy_v2.py','finance_period_control/period_factory.py',
        'payroll_workforce_allocation/events.py','payroll_workforce_allocation/lifecycle.py',
        'payroll_workforce_allocation/posting.py','shared_cost_allocation/engine.py',
    ]
    for rel in paths:
        source=(ROOT/rel).read_text();ast.parse(source)
        assert 'get_company_effective_setting' in source
    helper=(ROOT/'enterprise_foundation/effective_settings.py').read_text()
    assert 'frappe.db.get_value("Company"' not in helper and 'Use Global' in helper

def test_migration_is_idempotent_and_non_destructive():
    source=(ROOT/'patches/v6_1/migrate_finance_payroll_shared_settings.py').read_text();ast.parse(source)
    for token in ('FIELD_MAP','current not in','doc.save()'): assert token in source
    for token in ('delete_doc','delete from','frappe.db.delete'): assert token not in source

def test_migration_allows_untouched_schema_defaults():
    source=(ROOT/'patches/v6_1/migrate_finance_payroll_shared_settings.py').read_text()
    assert 'default_value = df.default' in source
    assert '"Use Global", default_value' in source
