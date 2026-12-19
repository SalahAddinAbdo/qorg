"""Executable, Frappe-independent regression checks for read-only reconciliation."""
import copy
import importlib.util
from pathlib import Path

MODULE = Path(__file__).resolve().parents[1] / 'page_content_reconciliation.py'
spec = importlib.util.spec_from_file_location('qorg_phase_e_reconciliation', MODULE)
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)


def find(result, label):
    return next(item for item in result['coverage'] if item['indicator'] == label)


def test_deleted_row_is_review_only_not_restored():
    rows = []
    original = copy.deepcopy(rows)
    result = mod.reconcile_my_work(rows)
    assert find(result, 'All Open Work')['status'] == 'missing_review_only'
    assert result['ready_for_native_card_retirement'] is False
    assert result['write_performed'] is False
    assert rows == original


def test_disabled_row_is_respected_and_preserved():
    rows = [{'name': 'row-1', 'registered_indicator': 'All Open Work', 'enabled': 0, 'idx': 3}]
    before = copy.deepcopy(rows)
    result = mod.reconcile_my_work(rows)
    item = find(result, 'All Open Work')
    assert item['status'] == 'configured_disabled'
    assert item['rows'][0]['row_id'] == 'row-1'
    assert item['rows'][0]['order'] == 3
    assert rows == before


def test_conflicting_source_and_unknown_indicator_block_retirement():
    rows = [
        {'registered_indicator': 'All Open Work', 'enabled': 1, 'widget_definition': 'other-widget'},
        {'registered_indicator': 'Unknown Custom Metric', 'enabled': 1},
    ]
    result = mod.reconcile_my_work(rows)
    assert find(result, 'All Open Work')['status'] == 'conflict'
    assert result['unknown_registered_indicators'] == ['Unknown Custom Metric']
    assert result['ready_for_native_card_retirement'] is False


def test_repeated_reconciliation_is_deterministic_and_does_not_mutate():
    rows = [{'name': 'row-2', 'registered_indicator': 'Assigned Tasks', 'enabled': 1}]
    switches = {'my_work_show_overdue': False}
    before_rows, before_switches = copy.deepcopy(rows), copy.deepcopy(switches)
    first = mod.reconcile_my_work(rows, switches)
    second = mod.reconcile_my_work(rows, switches)
    assert first == second
    assert find(first, 'Overdue Work')['status'] == 'disabled_by_setting'
    assert rows == before_rows and switches == before_switches
