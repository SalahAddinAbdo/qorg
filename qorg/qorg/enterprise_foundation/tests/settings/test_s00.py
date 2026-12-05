import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_company_settings_are_grouped_by_business_domain():
    path=ROOT/'doctype/company_feature_settings/company_feature_settings.json'
    data=json.loads(path.read_text()); fields={f['fieldname']:f for f in data['fields']}
    for name in ('finance_budget_tab','payroll_tab','allowance_cost_tab','operations_tab','attendance_tab','audit_tab'):
        assert fields[name]['fieldtype']=='Tab Break'
    for name in ('enable_budget_control','default_payroll_cost_policy','enable_service_allowance','enable_shared_cost_allocation','default_procurement_policy','enable_travel_management','enable_fleet_management'):
        assert name in fields

def test_effective_setting_precedence_utility_is_safe_and_explicit():
    source=(ROOT/'enterprise_foundation/effective_settings.py').read_text(); ast.parse(source)
    for token in ('document_value','get_company_settings','global_doctype','return default','is_company_feature_enabled'):
        assert token in source
    assert '.insert(' not in source and '.save(' not in source

def test_foundation_patch_does_not_migrate_or_delete_values():
    source=(ROOT/'patches/v6_0/consolidate_company_settings_foundation.py').read_text(); ast.parse(source)
    assert 'clear_cache' in source
    for token in ('delete_doc','set_value','db_set','insert('): assert token not in source
