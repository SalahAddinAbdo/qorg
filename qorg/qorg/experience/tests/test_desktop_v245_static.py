from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop_v246.js').read_text()
CSS=(ROOT/'public/css/qorg_smart_desktop_v246.css').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def test_assets_are_v245_only():
 assert 'qorg_smart_desktop_v246.js' in HOOKS and 'qorg_smart_desktop_v246.css' in HOOKS
 assert 'qorg_smart_desktop_v244.js' not in HOOKS and 'qorg_smart_desktop_v244.css' not in HOOKS
def test_search_is_separate_full_width_grid_row():
 assert 'qorg-home-search-row' in JS
 assert '.qorg-home-search-row{grid-column:1/-1;grid-row:2' in CSS
def test_shortcuts_align_with_greeting():
 assert '.qorg-home-shortcuts{grid-column:2;grid-row:1;align-self:center}' in CSS
def test_native_tooltip_artifacts_are_removed():
 assert 'body > .tooltip,.tooltip.show' in JS
 assert 'removeAttribute("data-toggle")' in JS and 'removeAttribute("data-bs-toggle")' in JS
def test_cache_version_is_bumped():
 assert 'qorg.desktop.home.v246' in JS and 'version:"2.4.6"' in JS
