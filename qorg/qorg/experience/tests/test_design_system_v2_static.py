from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_v2_assets_registered_after_runtime():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    assert "/assets/qorg/js/qorg_surface_runtime.js" in hooks
    assert "/assets/qorg/css/qorg_design_system_v2.css" in hooks
    assert hooks.index("qorg_theme_runtime.js") < hooks.index("qorg_surface_runtime.js")
    assert hooks.index("qorg_theme_runtime.css") < hooks.index("qorg_design_system_v2.css")


def test_surface_runtime_uses_native_routes_and_is_idempotent():
    source = (ROOT / "public/js/qorg_surface_runtime.js").read_text(encoding="utf-8")
    assert "get_route?." in source
    assert "frappe.router?.on?.(\"change\"" in source
    assert "requestAnimationFrame" in source
    assert "qorg-component-dialog" in source
    assert "document.body.innerHTML" not in source
    assert "setInterval" not in source


def test_design_system_is_scoped_accessible_and_responsive():
    css = (ROOT / "public/css/qorg_design_system_v2.css").read_text(encoding="utf-8")
    assert "@layer qorg-tokens" in css
    assert 'html[data-qorg-scope="desk"]' in css
    assert ":focus-visible" in css
    assert "--qorg-v2-touch-target: 2.75rem" in css
    assert "@media (max-width: 767px)" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "margin-block-end" in css
    assert "padding-inline" in css
