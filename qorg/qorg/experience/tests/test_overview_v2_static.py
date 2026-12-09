from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[3]


def test_overview_uses_native_page_shell_and_v2_title():
    source = (ROOT / "qorg/page/qorg_home/qorg_home.js").read_text(encoding="utf-8")
    page = json.loads((ROOT / "qorg/page/qorg_home/qorg_home.json").read_text(encoding="utf-8"))
    assert 'title: __("Organization Overview")' in source
    assert page["title"] == "Organization Overview"
    assert 'frappe.set_route("desktop")' in source
    assert "qorg-overview-summary" in source
    assert 'this.render_role_snapshot(config.role_snapshot)' in source
    assert 'this.render_v2_sections(config)' in source
    assert "Workspace Home failed to load" not in source


def test_overview_payload_has_versioned_contract():
    service = (ROOT / "qorg/experience/home_service.py").read_text(encoding="utf-8")
    assert '"payload_schema": "qorg.overview.v2"' in service
    assert '"quick_actions": _safe_menu(get_quick_create_menu, 6)' in service
    assert '"open_items": _safe_menu(get_open_menu, 6)' in service
    assert '"module_counters": build_module_counters' in service
    assert '"role_snapshot": build_role_snapshot' in service


def test_overview_css_is_scoped_responsive_and_rtl_safe():
    hooks = (ROOT / "hooks.py").read_text(encoding="utf-8")
    css = (ROOT / "public/css/qorg_overview_v2.css").read_text(encoding="utf-8")
    assert "/assets/qorg/css/qorg_overview_v2.css" in hooks
    assert hooks.index("qorg_smart_home.css") < hooks.index("qorg_overview_v2.css")
    assert '.page-container[data-page-route="qorg-home"]' in css
    assert "margin-inline" in css
    assert "padding-inline" in css
    assert "@media (max-width: 520px)" in css
    assert ":focus-visible" in css
