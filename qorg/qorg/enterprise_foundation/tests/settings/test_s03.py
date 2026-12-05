import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_service_and_procurement_toggles_are_safe_tri_state():
    data=json.loads((ROOT/'doctype/company_feature_settings/company_feature_settings.json').read_text())
    fields={f['fieldname']:f for f in data['fields']}
    for name in ('enable_service_allowance','enable_procurement_controls'):
        assert fields[name]['fieldtype']=='Select'
        assert fields[name]['options'].splitlines()==['Use Global','Enabled','Disabled']
        assert fields[name]['default']=='Use Global'
    for name in ('posted_allocation_rollback_policy','original_cancellation_within_days','require_allocation_cancellation_reason'):
        assert name in fields

def test_service_allowance_and_procurement_consumers_use_canonical_state():
    service=(ROOT/'doctype/service_allowance_accrual/service_allowance_accrual.py').read_text();ast.parse(service)
    procurement=(ROOT/'procurement_contracting/material_request.py').read_text();ast.parse(procurement)
    assert 'is_company_setting_enabled("enable_service_allowance"' in service
    assert 'is_company_setting_enabled(' in procurement
    assert '"enable_procurement_controls"' in procurement
    assert 'global_doctype="Buying Settings"' in procurement

def test_rollback_consumers_and_patch_are_backward_compatible():
    engine=(ROOT/'shared_cost_allocation/engine.py').read_text();ast.parse(engine)
    for name in ('posted_allocation_rollback_policy','original_cancellation_within_days','require_allocation_cancellation_reason'):
        assert f'"{name}"' in engine
    patch=(ROOT/'patches/v6_2/migrate_service_procurement_settings.py').read_text();ast.parse(patch)
    assert 'ROLLBACK_MAP' in patch and 'doc.save()' in patch
    for token in ('delete_doc','frappe.db.delete','delete from'): assert token not in patch
