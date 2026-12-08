from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_semantic_tokens_are_centralized_once():
    tokens = (ROOT / "qorg/public/css/qorg_ui_tokens.css").read_text()
    runtime = (ROOT / "qorg/public/css/qorg_theme_runtime.css").read_text()
    for token in (
        "--qorg-component-surface", "--qorg-control-background",
        "--qorg-row-hover-background", "--qorg-row-selected-background",
        "--qorg-option-hover-background", "--qorg-option-selected-background",
    ):
        assert tokens.count(token) >= 1
    assert "Q Org semantic component tokens for Frappe UI islands" not in runtime
    assert tokens.count(':root[data-qorg-scope="desk"]') == 1
    assert tokens.count(':root[data-qorg-scope="web"]') == 1
    assert "--qorg-desk-card-radius" in tokens
    assert "--qorg-web-card-radius" in tokens


def test_desk_adapter_covers_supported_global_contracts_without_local_doctypes():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    for marker in (
        ".control-input input.form-control", ".awesomplete > ul > li",
        ".dropdown-menu .dropdown-item", ".number-card", ".shortcut-widget-box",
        ".standard-sidebar-item.active-sidebar",
    ):
        assert marker in source
    for forbidden in (
        "table.embedded-list-table tbody tr", ".datatable .dt-row",
        ".grid-body .grid-row", ".form-grid .grid-row", ".report-list .list-row",
        "tasks_html", "data-fieldname=", "Project", "Document Cycles",
    ):
        assert forbidden not in source


def test_adapter_does_not_paint_generic_form_control_wrappers():
    source = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert ':is(.form-control,' not in source
    assert ".control-input input.form-control" in source
    assert "background: var(--qorg-component-surface)" not in source


def test_adapter_is_last_for_desk_and_web():
    hooks = (ROOT / "qorg/hooks.py").read_text()
    assert hooks.count("qorg_component_theme_adapter.css") == 2
    for block, closing_anchor in (
        ("app_include_css", "# =============================================================================="),
        ("web_include_css", "web_include_js"),
    ):
        start = hooks.index(block)
        end = hooks.index(closing_anchor, start)
        fragment = hooks[start:end]
        entries = [line.strip() for line in fragment.splitlines() if "/assets/qorg/css/" in line]
        assert "qorg_component_theme_adapter.css" in entries[-1]
        assert fragment.index("qorg_theme_runtime.css") < fragment.index("qorg_component_theme_adapter.css")


def test_island_adapter_covers_shadow_and_frappe_ui_contracts_globally():
    source = (ROOT / "islands/src/shared/theme.css").read_text()
    for marker in (
        ":host", ".frappe-island-root", 'data-slot="trigger"',
        'data-slot="input"', 'data-slot="list-row"',
        'data-slot="content"', 'data-slot="item"', 'data-highlighted',
        'data-state="checked"', 'data-slot="item-list-row"',
    ):
        assert marker in source
    for forbidden in ("data-fieldname", "tasks_html", "Document Cycles"):
        assert forbidden not in source

def test_legacy_theme_fix_layers_are_consolidated_and_retired():
    hooks = (ROOT / "qorg/hooks.py").read_text()
    runtime = (ROOT / "qorg/public/css/qorg_theme_runtime.css").read_text()
    for legacy_name, marker in (
        ("qorg_theme_runtime_v133_fix.css", "MERGED SOURCE: qorg_theme_runtime_v133_fix.css"),
        ("qorg_theme_runtime_v135_fix.css", "MERGED SOURCE: qorg_theme_runtime_v135_fix.css"),
    ):
        assert marker in runtime
        assert legacy_name not in hooks
        assert not (ROOT / "qorg/public/css" / legacy_name).exists()

