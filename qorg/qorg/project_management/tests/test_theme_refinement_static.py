from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_generic_adapter_does_not_color_table_or_list_rows():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    for forbidden in (
        "table.embedded-list-table tbody tr",
        ".datatable .dt-row",
        ".grid-body .grid-row",
        ".form-grid .grid-row",
        "--qorg-row-hover-background) !important",
        "--qorg-row-selected-background) !important",
    ):
        assert forbidden not in source


def test_island_adapter_does_not_color_list_rows():
    source = (ROOT / "islands/src/shared/theme.css").read_text()
    assert '[data-slot="list-row"][data-interactive]:hover' not in source
    assert '[data-slot="list-row"][data-state="active"]' not in source
    assert '[data-slot="list-row"][data-state="checked"]' not in source
    assert '[data-slot="item"][data-highlighted]' in source


def test_workspace_hover_shadow_is_reduced():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert "box-shadow: 0 5px 14px rgb(0 0 0 / .055) !important" in source
    assert ".shortcut-widget-box" in source
    assert ".number-widget-box" in source


def test_sidebar_active_style_uses_theme_blend_without_shadow():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert ".standard-sidebar-item:is(.selected,.active)" in source
    assert "var(--qorg-brand-primary) 12%" in source
    assert "var(--qorg-secondary-color) 10%" in source
    assert "inset-inline-start: 0" in source
    assert "box-shadow: none !important" in source
