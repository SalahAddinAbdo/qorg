import importlib.util
import sys
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

def load_module(monkeypatch, widgets):
    for name in ("qorg", "qorg.qorg", "qorg.qorg.experience"):
        monkeypatch.setitem(sys.modules, name, types.ModuleType(name))
    registry = types.ModuleType("qorg.qorg.experience.widget_registry")
    registry.resolve_widgets = lambda **kwargs: widgets
    monkeypatch.setitem(sys.modules, registry.__name__, registry)
    path = ROOT / "qorg/experience/widget_runtime.py"
    spec = importlib.util.spec_from_file_location("batch10_runtime", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_allowlisted_binding_does_not_execute_configured_methods(monkeypatch):
    widgets = [
        {"widget_key": "untrusted", "label": "Untrusted", "type": "Action", "provider": "unsafe.method"},
        {"widget_key": "my_work_assignments", "label": "Tasks", "type": "List", "sequence": 2, "item_limit": 1},
        {"widget_key": "attention_center", "label": "Attention", "type": "Attention", "sequence": 1},
    ]
    module = load_module(monkeypatch, widgets)
    items = [{"label": "First", "provider": "todo", "route": ["Form", "Task", "A"]},
             {"label": "Second", "provider": "workflow", "route": ["Form", "Task", "B"]}]
    result = module.bind_page_widgets("my-work-center", user="test@example.com", data={"items": items})
    assert [x["key"] for x in result] == ["attention_center", "my_work_assignments"]
    assert result[1]["count"] == 1 and len(result[1]["items"]) == 1
    assert all(x["key"] != "untrusted" for x in result)

def test_empty_and_unsupported_surface(monkeypatch):
    module = load_module(monkeypatch, [{"widget_key": "executive_metrics", "label": "KPI", "type": "Metric"}])
    assert module.bind_page_widgets("my-work-center", user="a") == []
    assert module.bind_page_widgets("executive-brief", user="a")[0]["state"] == "empty"
