"""Contract checks for every configured procurement, sales and fleet adapter."""
from pathlib import Path
import ast
SRC = Path(__file__).resolve().parents[1] / 'journey_domain_adapters.py'
TREE = ast.parse(SRC.read_text())


def assignment(name):
    for node in TREE.body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and target.id == name for target in node.targets):
            return ast.literal_eval(node.value)
    raise AssertionError(f'Missing {name}')


def test_every_child_reference_adapter_uses_shared_parent_permission_resolver():
    adapters = assignment('CHILD_REFERENCE_ADAPTERS')
    assert set(adapters) == {'procure_to_pay', 'order_to_cash'}
    assert sum(len(items) for stages in adapters.values() for items in stages.values()) >= 8
    source = SRC.read_text()
    assert '_parent_names_from_child(parent_doctype, child_doctype, reference_field, doc.name)' in source
    assert 'names = list(dict.fromkeys(name for name in rows if name and _readable("Payment Entry", name)))' in source


def test_fleet_child_evidence_is_from_open_parent_document():
    adapters = assignment('PARENT_CHILD_ADAPTERS')
    assert 'fleet_lifecycle' in adapters
    source = SRC.read_text()
    assert 'doc.doctype != "Vehicle Trip"' in source
    assert 'doc.get(table_field)' in source


def test_parent_evidence_defense_in_depth():
    source = SRC.read_text()
    assert 'if not _readable(parent_doctype, name):' in source
    assert 'if not _readable(parent_doctype):' in source
    assert 'if not _readable("Payment Entry"):' in source
