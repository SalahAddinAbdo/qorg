"""Frappe-independent contract checks for the non-invasive first phase."""
import importlib.util
from pathlib import Path
import pytest

MODULE = Path(__file__).resolve().parents[1] / 'page_content_contract.py'
spec = importlib.util.spec_from_file_location('phase1_page_content_contract', MODULE)
mod = importlib.util.module_from_spec(spec)
import sys
sys.modules[spec.name] = mod
spec.loader.exec_module(mod)


def row(**changes):
    result = {'name': 'row-1', 'idx': 1, 'label': 'Open Tasks', 'doctype_name': 'Task',
              'click_action': 'Open Filtered List', 'enabled': 1}
    result.update(changes)
    return result


def test_direct_doctype_needs_no_widget():
    item = mod.normalize_item(row(), page='executive-brief')
    assert (item.source_type, item.source_reference, item.content_type) == ('Direct DocType', 'Task', 'Metric')


def test_direct_doctype_can_use_both_styles():
    assert mod.normalize_item(row(card_design='Summary Card'), page='my-work-center').card_design == 'Summary Card'
    assert mod.normalize_item(row(card_design='Standard Card'), page='my-work-center').card_design == 'Standard Card'


def test_widget_type_is_authoritative():
    item = mod.normalize_item(row(doctype_name=None, widget_definition='KPI-A', card_design='Standard Card'),
                              page='executive-brief', widget_type='Metric')
    assert item.source_type == 'Widget Definition'
    with pytest.raises(mod.ContentContractError):
        mod.normalize_item(row(doctype_name=None, widget_definition='CHART-A', card_design='Summary Card'),
                           page='executive-brief', widget_type='Chart')


def test_ambiguous_source_rejected():
    with pytest.raises(mod.ContentContractError):
        mod.normalize_item(row(widget_definition='KPI-A'), page='executive-brief', widget_type='Metric')


def test_chart_and_table_allowed_in_my_work():
    for kind in ('Chart', 'Table'):
        item = mod.normalize_item(row(doctype_name=None, widget_definition='W-1', click_action='No Action',
                                      display_placement='After Main Content'), page='my-work-center', widget_type=kind)
        assert item.content_type == kind


def test_arrangement_preserves_relative_order_and_excludes_disabled():
    items = [mod.normalize_item(row(name=str(i), idx=i, card_design=design, enabled=enabled), page='executive-brief')
             for i, design, enabled in [(1,'Summary Card',1),(2,'Standard Card',1),(3,'Summary Card',1),
                                        (4,'Standard Card',0),(5,'Standard Card',1)]]
    groups = mod.arrange_items(items)
    assert [x.order for x in groups['standard']] == [2,5]
    assert [x.order for x in groups['summary']] == [1,3]


def test_empty_configuration_does_not_generate_defaults():
    assert mod.arrange_items([]) == {'standard': [], 'summary': [], 'visualizations': []}


def test_navigation_fails_closed_without_resolved_destination():
    item = mod.normalize_item(row(), page='executive-brief')
    assert mod.navigation_contract(item)['available'] is False
    assert mod.navigation_contract(item, resolved_target={'doctype':'Task','filters':{'status':'Open'}})['available'] is True


def test_invalid_source_and_placement():
    with pytest.raises(mod.ContentContractError):
        mod.normalize_item(row(doctype_name=None), page='executive-brief')
    with pytest.raises(mod.ContentContractError):
        mod.normalize_item(row(display_placement='After Metrics'), page='executive-brief')
