from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_smart_desktop_assets_are_registered():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    assert "/assets/qorg/js/qorg_smart_desktop.js" in hooks
    assert "/assets/qorg/css/qorg_smart_desktop.css" in hooks


def test_smart_desktop_progressively_enhances_native_surface():
    source = (ROOT / "public/js/qorg_smart_desktop.js").read_text(encoding="utf-8")
    assert "#page-desktop" in source
    assert "#page-apps" in source
    assert '["desktop", "apps"]' in source
    assert "qorg-smart-desktop-search" in source
    assert "qorg.qorg.experience.api.get_effective_experience" in source
    assert "frappe.router?.on?.(\"change\"" in source
    assert 'frappe.set_route("workspace", "management-overview")' in source
    assert 'frappe.set_route("qorg-home")' not in source
    assert "innerHTML" in source
    assert "replaceChildren" not in source
    assert "document.body.innerHTML" not in source


def test_smart_desktop_has_accessible_responsive_fallbacks():
    css = (ROOT / "public/css/qorg_smart_desktop.css").read_text(encoding="utf-8")
    assert "@media (max-width: 767px)" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    assert "focus-visible" in css
    assert "margin-inline" in css
    assert "padding-inline" in css
    assert "qorg-action-rail" in css
