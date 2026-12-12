"""Focused regression tests for cancelled and partial evidence."""
import importlib.util
import sys
from pathlib import Path
from types import SimpleNamespace
SRC=Path(__file__).resolve().parents[1]/'journey_evidence.py'

def load():
    fake=SimpleNamespace(db=SimpleNamespace(),has_permission=lambda *args:True)
    prior=sys.modules.get('frappe');sys.modules['frappe']=fake
    try:
        # Stub metrics imported by the evidence module.
        import types
        module_key='qorg.qorg.experience.journey_metrics'
        original=sys.modules.get(module_key)
        sys.modules[module_key]=types.SimpleNamespace(get_document_metrics=lambda *args:{},completion_from_metrics=lambda *args:None)
        try:
            spec=importlib.util.spec_from_file_location('isolated_evidence_summary',SRC)
            module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
        finally:
            if original is None:sys.modules.pop(module_key,None)
            else:sys.modules[module_key]=original
    finally:
        if prior is None:sys.modules.pop('frappe',None)
        else:sys.modules['frappe']=prior
    return module

def test_cancelled_never_counts_as_completed():
    m=load()
    assert m.summarize_evidence([{'state':'cancelled'}])=='cancelled'
    assert m.summarize_evidence([{'state':'completed'},{'state':'cancelled'}])=='partial'
    assert m.summarize_evidence([{'state':'completed'},{'state':'cancelled'}],'All Linked Documents')=='partial'

def test_any_and_saved_policies():
    m=load()
    assert m.summarize_evidence([{'state':'completed'},{'state':'active'}],'Any Linked Document')=='completed'
    assert m.summarize_evidence([{'state':'active'}],'Saved Document')=='completed'
    assert m.summarize_evidence([{'state':'cancelled'}],'Saved Document')=='cancelled'
    assert m.summarize_evidence([])=='available'
