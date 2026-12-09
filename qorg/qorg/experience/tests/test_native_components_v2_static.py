from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def test_component_runtime_and_css_are_registered_in_order():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    assert "/assets/qorg/js/experience_component_runtime.js" in hooks
    assert "/assets/qorg/css/experience_components_v2.css" in hooks
    assert hooks.index("qorg_surface_runtime.js") < hooks.index("experience_component_runtime.js")
    assert hooks.index("qorg_native_navigation.css") < hooks.index("experience_components_v2.css")


def test_runtime_enhances_native_components_without_replacing_them():
    source = (ROOT / "public/js/experience_component_runtime.js").read_text(encoding="utf-8")
    for marker in ("experience-form-surface", "experience-list-surface", "experience-report-surface", "experience-dialog-surface", "experience-grid-surface"):
        assert marker in source
    assert "frappe.router?.on?.(\"change\"" in source
    assert '$(document).on("form-refresh shown.bs.modal"' in source
    assert "setInterval" not in source
    assert "document.body.innerHTML" not in source
    assert "frappe.call" not in source


def test_component_css_is_scoped_accessible_responsive_and_rtl_safe():
    css = (ROOT / "public/css/experience_components_v2.css").read_text(encoding="utf-8")
    assert 'html[data-qorg-scope="desk"]' in css
    assert "html.qorg-surface-form" in css
    assert ":focus" in css
    assert "--qorg-v2-touch-target" in css
    assert "padding-inline" in css
    assert "border-block-end" in css
    assert "@media (max-width: 767px)" in css
    assert "@media (prefers-reduced-motion: reduce)" in css
    canonical, separator, compatibility = css.partition("/* v4.0 consolidated native component adapter */")
    assert "!important" not in canonical
    assert separator and "!important" in compatibility  # documented, temporary Frappe compatibility owner


def test_form_bootstrap_has_neutral_operational_messages():
    source = (ROOT / "public/js/qorg_form_bootstrap.js").read_text(encoding="utf-8")
    assert "Q Org form bootstrap failed" not in source
    assert "Form bootstrap failed" in source
