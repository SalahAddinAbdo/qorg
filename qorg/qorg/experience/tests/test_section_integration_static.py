"""Regression checks for the fixed page-section model."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_fixed_section_visibility_and_theme():
    js=(ROOT/'public/js/experience_page_components.js').read_text()
    css=(ROOT/'public/css/experience_page_components.css').read_text()
    assert 'modeVisibility' in js
    assert 'experience-configured-metrics' in js
    assert 'experience-linked-widget-metrics' in js
    assert 'experience-content-widgets' in js
    assert '--experience-accent' in js
    assert '[hidden]' in css
    assert 'groups.get(key).nodes.push(node)' not in js
