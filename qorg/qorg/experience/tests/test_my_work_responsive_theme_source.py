"""Source contracts for the consolidated My Work Center presentation."""
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
PUBLIC = ROOT.parent / 'public'

def test_single_layout_and_stylesheet_order():
    css = (PUBLIC / 'css/experience_shared_pages.css').read_text()
    hooks = (ROOT.parent / 'hooks.py').read_text()
    assert css.count('\n:is(.experience-my-work,.experience-executive-brief){') == 1
    assert '@media(max-width:1200px)' in css
    assert ':is(.experience-my-work,.experience-executive-brief)>.mw-responsibilities,:is(.experience-my-work,.experience-executive-brief)>.mw-attention{grid-column:1/-1}' in css
    assert hooks.index('experience_page_components.css') < hooks.index('experience_shared_pages.css')

def test_native_design_classes_and_theme_colors():
    css = (PUBLIC / 'css/experience_shared_pages.css').read_text()
    js = (ROOT / 'page/my_work_center/my_work_center.js').read_text()
    shared = (PUBLIC / 'js/experience_page_components.js').read_text()
    for token in ('qorg-wp-header', 'qorg-home-metric--action', 'qorg-home-metric__icon'):
        assert token in (js + shared) and token in css
    assert 'qorg-wp-action' in shared and 'qorg-wp-metric' in shared
    assert "item.style || 'Secondary'" in shared
    assert "['light_colors'" in shared and "['dark_colors'" in shared
    assert '--qorg-wp-card-1' in css and '--qorg-wp-card-2' in css
    assert 'prefers-reduced-motion' in css
