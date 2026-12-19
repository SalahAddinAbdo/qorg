"""Non-destructive My Work reconciliation contract tests."""
import importlib.util
import sys
from pathlib import Path

PATH = Path(__file__).resolve().parents[1] / 'page_content_reconciliation.py'
spec = importlib.util.spec_from_file_location('page_content_reconciliation_phase6', PATH)
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)


def test_empty_settings_never_populates_missing_rows():
    rows = []
    result = module.reconcile_my_work(rows)
    assert rows == []
    assert result['write_performed'] is False
    assert result['ready_for_native_card_retirement'] is False
    assert all(item['status'] == 'missing_review_only' for item in result['coverage'])


def test_disabled_row_is_intentional_not_missing():
    rows = [{'name':'r1','idx':1,'registered_indicator':'Pending Approvals','enabled':0}]
    result = module.reconcile_my_work(rows)
    item = next(x for x in result['coverage'] if x['indicator']=='Pending Approvals')
    assert item['status']=='configured_disabled'
    assert item['rows'][0]['row_id']=='r1'


def test_source_conflicts_and_unknown_entries_reported():
    rows = [{'registered_indicator':'Assigned Tasks','doctype_name':'Task','enabled':1},
            {'registered_indicator':'Unregistered KPI','enabled':1}]
    result = module.reconcile_my_work(rows)
    assert next(x for x in result['coverage'] if x['indicator']=='Assigned Tasks')['status']=='conflict'
    assert result['unknown_registered_indicators']==['Unregistered KPI']


def test_complete_configuration_is_eligible_only_for_visual_acceptance():
    rows=[{'registered_indicator':name,'enabled':1,'idx':i} for i,(name,*_) in enumerate(module.WORK_INDICATORS,1)]
    result=module.reconcile_my_work(rows)
    assert result['ready_for_native_card_retirement']
    assert result['requires_visual_acceptance']
    assert result['write_performed'] is False


def test_disabled_setting_never_generates_suggested_row():
    result=module.reconcile_my_work([], {'my_work_show_tasks':False})
    item=next(x for x in result['coverage'] if x['indicator']=='Assigned Tasks')
    assert item['status']=='disabled_by_setting'
