from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_native_frappe_row_interaction_is_not_overridden():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    for forbidden in (
        "table.embedded-list-table tbody tr",
        ".datatable .dt-row",
        ".grid-body .grid-row",
        ".form-grid .grid-row",
        ".report-list .list-row",
        "--qorg-row-hover-background) !important",
        "--qorg-row-selected-background) !important",
    ):
        assert forbidden not in source


def test_sidebar_uses_actual_active_sidebar_contract():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert ".standard-sidebar-item.active-sidebar" in source
    assert ".standard-sidebar-item:has(.active-sidebar)" in source
    assert ".active-sidebar.standard-sidebar-item" in source
    assert ".standard-sidebar-item:is(.selected,.active)" not in source


def test_sidebar_style_uses_theme_tokens_and_rtl_safe_accent():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert "var(--qorg-brand-primary) 12%" in source
    assert "var(--qorg-secondary-color) 10%" in source
    assert "var(--qorg-sidebar-bg" in source
    assert "inset-inline-start: 0" in source
    assert "box-shadow: none !important" in source


def test_workspace_shadow_remains_restrained():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert "box-shadow: 0 5px 14px rgb(0 0 0 / .055) !important" in source
