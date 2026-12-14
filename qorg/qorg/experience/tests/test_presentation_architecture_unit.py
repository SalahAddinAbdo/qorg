"""Isolated contracts; no Bench database needed."""
import importlib.util
from pathlib import Path
from types import ModuleType, SimpleNamespace
import sys
import pytest

SOURCE = Path(__file__).resolve().parents[1] / 'workspace_presentation.py'

class Row(dict):
    __getattr__ = dict.get
    def as_dict(self): return dict(self)

@pytest.fixture
def service(monkeypatch):
    frappe = ModuleType('frappe')
    frappe.whitelist = lambda *args, **kwargs: (lambda f: f)
    frappe.session = SimpleNamespace(user='member@example.com')
    frappe.db = SimpleNamespace(exists=lambda *a: True)
    frappe.get_meta = lambda name: SimpleNamespace(fields=[SimpleNamespace(fieldname='status')])
    frappe.has_permission = lambda *a, **kw: True
    frappe.get_list = lambda *a, **kw: [{'value': 7}]
    frappe.get_cached_doc = lambda name: Row()
    frappe.get_traceback = lambda: 'traceback'
    frappe.log_error = lambda **kw: None
    monkeypatch.setitem(sys.modules, 'frappe', frappe)
    spec = importlib.util.spec_from_file_location('isolated_workspace_presentation', SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module, frappe

def test_duplicate_filter_rejected(service):
    module, _ = service
    row = Row(doctype_name='Task', filter_1_field='status', filter_1_value='Open',
              filter_2_field='status', filter_2_value='Closed')
    with pytest.raises(ValueError, match='duplicate'):
        module._filters(row)

def test_unknown_field_rejected(service):
    module, _ = service
    with pytest.raises(ValueError, match='Invalid'):
        module._filters(Row(doctype_name='Task', filter_1_field='secret', filter_1_value='X'))

def test_valid_filter_preserved_for_navigation(service):
    module, frappe = service
    captured = {}
    frappe.get_list = lambda *a, **kw: captured.update(kw) or [{'value': 4}]
    row = Row(doctype_name='Task', enabled=1, label='Open', filter_1_field='status',
              filter_1_value='Open', only_my_records=1)
    result = module.build_metric_rows([row], settings=Row(), limit=4)
    assert result[0]['value'] == 4
    assert result[0]['filters'] == captured['filters']
    assert result[0]['filters']['owner'] == ['=', 'member@example.com']

def test_failed_count_is_unavailable_not_a_valid_zero(service):
    module, frappe = service
    def fail(*args, **kwargs): raise RuntimeError('backend unavailable')
    frappe.get_list = fail
    result = module.build_metric_rows([Row(doctype_name='Task', enabled=1)], settings=Row())
    assert result[0]['unavailable'] is True
    assert result[0]['value'] == 0

def test_actions_require_destination_permissions(service):
    module, frappe = service
    frappe.has_permission = lambda *a, **kw: False
    assert not module._allowed(Row(action_type='Open Page', page='private'))
    assert not module._allowed(Row(action_type='Open Workspace', workspace='private'))
    assert not module._allowed(Row(action_type='Advanced Route', route='/app/private'))
    assert not module._allowed(Row(action_type='New Document', document_type='Task'))

def test_owner_filter_conflict_fails_closed(service):
    module, frappe = service
    row = Row(doctype_name='Task', enabled=1, only_my_records=1,
              filter_1_field='owner', filter_1_operator='Not Equals',
              filter_1_value='member@example.com')
    result = module.build_metric_rows([row], settings=Row())
    assert result[0]['unavailable'] is True
    assert result[0]['filters'] == {}


def test_owner_filter_same_user_preserved(service):
    module, frappe = service
    captured = {}
    frappe.get_list = lambda *a, **kw: captured.update(kw) or [{'value': 2}]
    row = Row(doctype_name='Task', enabled=1, only_my_records=1,
              filter_1_field='owner', filter_1_operator='Equals',
              filter_1_value='member@example.com')
    result = module.build_metric_rows([row], settings=Row())
    assert result[0]['unavailable'] is False
    assert captured['filters']['owner'] == ['=', 'member@example.com']
