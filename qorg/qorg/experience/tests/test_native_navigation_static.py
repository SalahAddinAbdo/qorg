from pathlib import Path
import sys
import types

frappe = types.ModuleType("frappe")
frappe.whitelist = lambda *a, **k: (lambda fn: fn) if not a else a[0]
frappe.db = types.SimpleNamespace(exists=lambda *a, **k: False)
frappe.get_all = lambda *a, **k: []
frappe = sys.modules.setdefault("frappe", frappe)
if not hasattr(frappe, "whitelist"):
    frappe.whitelist = lambda *a, **k: (lambda fn: fn) if not a else a[0]
from qorg.qorg.experience.navigation_audit import audit_navigation_files

ROOT = Path(__file__).resolve().parents[3]


def test_navigation_metadata_is_coherent():
    result = audit_navigation_files()
    assert result["ok"], result["issues"]
    assert result["summary"]["sidebars"] == 9
    assert result["summary"]["workspaces"] == 9


def test_navigation_css_is_registered_and_scoped():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    css = (ROOT / "public/css/qorg_native_navigation.css").read_text(encoding="utf-8")
    assert "/assets/qorg/css/qorg_native_navigation.css" in hooks
    assert hooks.index("qorg_native_navigation.css") < hooks.index("qorg_native_workspace_experience.css")
    assert 'html[data-qorg-scope="desk"]' in css
    assert "border-inline-end" in css
    assert "margin-inline" in css
    assert "--qorg-v2-touch-target" in css
