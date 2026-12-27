"""Ensure My Work Summary Card uses the exact native CSS hooks and DOM order."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_native_summary_classes_and_markup_reused():
    native=(ROOT/'page/my_work_center/my_work_center.js').read_text()
    shared=(ROOT/'../public/js/experience_page_components.js').read_text()
    for value in ('mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action',
                  'mw-metric-icon qorg-home-metric__icon','mw-metric-label',
                  'mw-metric-context','mw-metric-arrow'):
        assert value in shared
    assert '<section class="mw-summary"' not in native
    assert 'experience-summary-host' in shared
    assert "const grid = $('<div class=\"mw-cards\"></div>')" in shared

def test_existing_native_css_is_unchanged_and_reused():
    css=(ROOT/'../public/css/my_work_center.css').read_text()
    for selector in ('.experience-my-work .mw-card.qorg-home-metric--action',
                     '.experience-my-work .mw-card .mw-metric-icon.qorg-home-metric__icon',
                     '.experience-my-work .mw-card .mw-metric-label',
                     '.experience-my-work .mw-card .mw-metric-context'):
        assert selector in css
    assert 'display:grid;grid-template-columns:64px minmax(0,1fr) auto' in css

def test_native_css_unmodified_from_main125():
    import hashlib
    # Approved native stylesheet fingerprint from the qorg-main128 baseline.
    path = ROOT / '../public/css/my_work_center.css'
    assert hashlib.sha256(path.read_bytes()).hexdigest() == '25fc36887b74771177755fc7c7c07eaa3fcf0b5cf5d35f196d5724e432e202d9'
