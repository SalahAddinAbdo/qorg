from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_theme_captures_host_values_and_overrides_root_theme_tokens():
    source = (ROOT / "islands/src/shared/theme.css").read_text()
    assert ":host {" in source
    assert ':host .frappe-island-root[data-theme="light"]' in source
    assert ':host .frappe-island-root[data-theme="dark"]' in source
    assert "--qorg-island-source-surface" in source
    assert "--surface-white: var(--qorg-island-source-surface) !important" in source


def test_theme_targets_actual_frappe_ui_dom_contract():
    source = (ROOT / "islands/src/shared/theme.css").read_text()
    for marker in (
        'data-slot="trigger"', 'role="combobox"', 'data-slot="input"',
        'data-slot="list-row"', 'data-interactive', 'data-slot="content"',
        'data-slot="item"', 'data-highlighted', 'data-state="checked"',
    ):
        assert marker in source


def test_theme_uses_qorg_design_system_sources():
    source = (ROOT / "islands/src/shared/theme.css").read_text()
    for marker in (
        "--qorg-surface-bg", "--qorg-control-bg", "--qorg-border",
        "--qorg-field-border", "--qorg-menu-hover-bg",
        "--qorg-menu-hover-text", "--qorg-desk-field-radius",
        "--qorg-desk-card-radius", "--qorg-brand-primary",
    ):
        assert marker in source
