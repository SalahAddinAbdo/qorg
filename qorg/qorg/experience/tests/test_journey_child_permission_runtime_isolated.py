"""Behavioral tests using a minimal Frappe stub; no production data."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace

SRC = Path(__file__).resolve().parents[1] / 'journey_domain_adapters.py'


def load_module(allowed):
    child_rows = {
        'Purchase Order Item': ['PO-READ', 'PO-DENIED'],
        'Payment Entry Reference': ['PAY-READ', 'PAY-DENIED'],
    }
    def get_all(doctype, **kwargs):
        assert doctype in child_rows
        return child_rows[doctype]
    fake = SimpleNamespace(
        db=SimpleNamespace(exists=lambda *args: True, get_value=lambda *args, **kwargs: None),
        has_permission=lambda doctype, action, name=None: name is None or name in allowed,
        get_meta=lambda doctype: SimpleNamespace(has_field=lambda field: True, title_field=None),
        get_all=get_all,
        get_list=lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError('Child get_list is forbidden')),
    )
    # Import the target module with mocked dependencies, not live Frappe.
    metrics = SimpleNamespace(get_document_metrics=lambda *args: {}, completion_from_metrics=lambda *args: None)
    prior = {key: sys.modules.get(key) for key in ('frappe', 'qorg.qorg.experience.journey_metrics')}
    sys.modules['frappe'] = fake
    sys.modules['qorg.qorg.experience.journey_metrics'] = metrics
    try:
        spec = importlib.util.spec_from_file_location('isolated_journey_domain_adapters', SRC)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for key, value in prior.items():
            if value is None: sys.modules.pop(key, None)
            else: sys.modules[key] = value
    return module


def test_child_reference_returns_only_readable_parent_names():
    module = load_module({'PO-READ'})
    assert module._parent_names_from_child('Purchase Order', 'Purchase Order Item', 'material_request', 'MR-1') == ['PO-READ']


def test_payment_reference_returns_only_readable_payment_evidence():
    module = load_module({'PAY-READ'})
    module._parent_evidence = lambda dt, names: [{'doctype': dt, 'name': name} for name in names]
    assert module._payment_reference_evidence('Purchase Invoice', 'PI-1') == [{'doctype': 'Payment Entry', 'name': 'PAY-READ'}]
