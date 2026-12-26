"""Phase-2 compatibility and schema checks without Frappe runtime."""
import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_card_design_added_to_existing_shared_child_without_new_doctype():
    d = json.loads((ROOT/'doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields = {f['fieldname']: f for f in d['fields']}
    assert fields['card_design']['options'].splitlines() == ['', 'Standard Card', 'Summary Card']
    assert 'parenttype' not in fields['card_design'].get('depends_on', '')
    assert len(d['field_order']) == len(set(d['field_order'])) == len(fields)


def test_direct_source_stays_optional_widget():
    d = json.loads((ROOT/'doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields = {f['fieldname']: f for f in d['fields']}
    assert not fields['widget_definition'].get('reqd')
    assert fields['doctype_name']['options'] == 'DocType'
    assert all(name in fields for name in ['filter_1_field', 'filter_2_field', 'only_my_records'])


def test_page_validation_preserves_existing_blank_style():
    source = (ROOT/'experience/page_presentation.py').read_text()
    assert "(None, '', 'Standard Card', 'Summary Card')" in source
    ast.parse(source)


def test_adapter_legacy_derived_doctype_only_if_same_as_widget():
    import sys, types, importlib.util
    base = ROOT/'experience'
    name = 'qorg.qorg.experience.page_content_contract'
    # Load pure modules with their normal fully qualified names without Frappe.
    for package in ['qorg', 'qorg.qorg', 'qorg.qorg.experience']:
        if package not in sys.modules:
            mod = types.ModuleType(package)
            mod.__path__ = []
            sys.modules[package] = mod
    for module in ['page_content_contract', 'page_content_settings']:
        spec = importlib.util.spec_from_file_location('qorg.qorg.experience.'+module, base/(module+'.py'))
        mod = importlib.util.module_from_spec(spec)
        sys.modules[spec.name] = mod
        spec.loader.exec_module(mod)
    from qorg.qorg.experience.page_content_settings import normalize_page_row
    from qorg.qorg.experience.page_content_contract import ContentContractError
    row = {'name':'r1','idx':1,'label':'Test','doctype_name':'Task','widget_definition':'KPI-1','click_action':'Open Filtered List'}
    item = normalize_page_row(row, page='executive-brief', widget_type='Metric', widget_doctype='Task')
    assert item.source_type == 'Widget Definition'
    import unittest
    with unittest.TestCase().assertRaises(ContentContractError):
        normalize_page_row(row, page='executive-brief', widget_type='Metric', widget_doctype='Project')
