"""Source contracts for the consolidated My Work Center presentation."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT.parent / 'public'

def test_single_layout_and_stylesheet_order():
    css = (PUBLIC / 'css/my_work_center.css').read_text()
    hooks = (ROOT.parent / 'hooks.py').read_text()
    assert css.count('\n.experience-my-work{') == 1
    assert '@media(max-width:1200px)' in css
    assert '.experience-my-work>.mw-responsibilities,.experience-my-work>.mw-attention{grid-column:1/-1}' in css
    assert hooks.index('experience_page_components.css') < hooks.index('my_work_center.css')

def test_native_design_classes_and_theme_colors():
    css = (PUBLIC / 'css/my_work_center.css').read_text()
    js = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    shared = (PUBLIC / 'js/experience_page_components.js').read_text()
    for token in ('qorg-wp-header', 'qorg-home-metric--action', 'qorg-home-metric__icon'):
        assert token in js and token in css
    assert 'qorg-wp-action' in shared and 'qorg-wp-metric' in shared
    assert "item.style || 'Secondary'" in shared
    assert "['light_colors'" in shared and "['dark_colors'" in shared
    assert '--mw-metric-dark-1' in css and '--mw-metric-light-1' in css
    assert 'prefers-reduced-motion' in css
