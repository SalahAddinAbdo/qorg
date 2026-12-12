import ast, importlib.util, sys, types
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_provisioner_idempotent_and_non_destructive(monkeypatch):
    calls=[]
    db=types.SimpleNamespace(exists=lambda doctype, name: doctype=="DocType" or name=="existing")
    frappe=types.ModuleType("frappe");frappe.db=db
    frappe.get_doc=lambda values: types.SimpleNamespace(insert=lambda **kw:calls.append(values["widget_key"]))
    registry=types.ModuleType("qorg.qorg.experience.widget_registry")
    registry.BUILTINS={"existing":{"label":"Existing","type":"Metric","provider":"qorg.safe","placement":"Executive Brief","interaction":"Route","refresh":"Manual","definition":"Existing","surfaces":("executive-brief",)},"missing":{"label":"Missing","type":"List","provider":"qorg.safe","placement":"My Work Center","interaction":"Route","refresh":"On Load","definition":"Missing","surfaces":("my-work-center",)}}
    for name in ("qorg","qorg.qorg","qorg.qorg.experience"):
        monkeypatch.setitem(sys.modules,name,types.ModuleType(name))
    monkeypatch.setitem(sys.modules,"frappe",frappe)
    monkeypatch.setitem(sys.modules,registry.__name__,registry)
    path=ROOT/"qorg/experience/widget_defaults.py"
    spec=importlib.util.spec_from_file_location("widget_defaults_test",path)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    assert len(mod.default_widget_records())==2
    mod.provision_widget_definitions()
    assert calls==["missing"]

def test_hooks_and_safe_registry():
    hooks=(ROOT/"hooks.py").read_text()
    registry=(ROOT/"qorg/experience/widget_registry.py").read_text()
    assert 'widget_defaults.provision_widget_definitions' in hooks
    assert 'if key in BUILTINS and key not in result:' in registry
    assert 'result.pop(key, None)' in registry
    ast.parse(registry)
