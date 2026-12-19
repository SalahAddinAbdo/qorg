"""Ensure My Work Summary Card uses the exact native CSS hooks and DOM order."""
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]

def test_native_summary_classes_and_markup_reused():
    native=(ROOT/'page/my_work_center/my_work_center.js').read_text()
    shared=(ROOT/'../public/js/experience_page_components.js').read_text()
    for value in ('mw-card mw-desktop-card qorg-home-metric qorg-home-metric--action',
                  'mw-metric-icon qorg-home-metric__icon','mw-metric-label',
                  'mw-metric-context','mw-metric-arrow'):
        assert value in native and value in shared
    assert "const nativeSummary = root.hasClass('experience-my-work')" in shared
    assert "const grid = nativeSummary ? $('<div class=\"mw-cards\"></div>')" in shared

def test_existing_native_css_is_unchanged_and_reused():
    css=(ROOT/'../public/css/my_work_center.css').read_text()
    for selector in ('.experience-my-work .mw-card.qorg-home-metric--action',
                     '.experience-my-work .mw-card .mw-metric-icon.qorg-home-metric__icon',
                     '.experience-my-work .mw-card .mw-metric-label',
                     '.experience-my-work .mw-card .mw-metric-context'):
        assert selector in css
    assert 'display:grid;grid-template-columns:64px minmax(0,1fr) auto' in css

def test_native_css_unmodified_from_main125():
    import zipfile
    with zipfile.ZipFile('/mnt/data/qorg-main125.txt') as z:
        path='qorg/public/css/my_work_center.css'
        assert (ROOT.parent.parent/path).read_bytes()==z.read('qorg-main/'+path)
