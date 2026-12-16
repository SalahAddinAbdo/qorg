"""Source-level regression checks; real browser/Frappe acceptance remains required."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT.parent / 'public'


def test_responsive_grid_does_not_create_implicit_tablet_column():
    css = (PUBLIC / 'css/my_work_center.css').read_text()
    assert '@media(max-width:1200px)' in css
    assert 'grid-template-columns:minmax(0,1fr)!important' in css
    assert '.experience-my-work>.mw-attention' in css
    assert 'grid-column:1/-1!important' in css
    assert '@media(max-width:480px)' in css


def test_workspace_and_desktop_patterns_are_scoped_and_theme_aware():
    css = (PUBLIC / 'css/my_work_center.css').read_text()
    for token in ('mw-workspace-header', 'mw-desktop-card', 'mw-workspace-metric',
                  '--experience-accent', '--qorg-brand-primary', '--mw-metric-light-1',
                  '--mw-metric-dark-1', '[data-theme="dark"]', 'prefers-reduced-motion'):
        assert token in css
    js = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    assert 'mw-desktop-card' in js and 'mw-workspace-header' in js
    shared = (PUBLIC / 'js/experience_page_components.js').read_text()
    assert 'mw-workspace-metric' in shared
    assert "['light_colors'" in shared and "['dark_colors'" in shared
