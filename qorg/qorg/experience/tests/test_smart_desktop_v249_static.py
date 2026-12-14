from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop_v249.js').read_text()
CSS=(ROOT/'public/css/qorg_smart_desktop_v249.css').read_text()
HEADER=(ROOT/'public/js/qorg_smart_header.js').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def test_assets_are_v249_only():
 assert 'qorg_smart_desktop_v249.js' in HOOKS and 'qorg_smart_desktop_v249.css' in HOOKS
 assert 'qorg_smart_desktop_v248.js' not in HOOKS and 'qorg_smart_desktop_v248.css' not in HOOKS
def test_v248_masthead_and_search_fixes_remain():
 assert '<h2>${esc(greeting())}' in JS
 assert 'function nativeSearch()' in JS and 'qorg-home-search' in JS
 assert 'grid-template-areas:"welcome shortcuts" "search search"' in CSS
def test_native_inline_grid_is_replaced():
 assert 'setProperty("display","flex","important")' in JS
 assert 'removeProperty("grid-template-columns")' in JS
def test_every_row_is_centered_in_both_directions():
 assert 'justify-content:center!important' in CSS
 assert 'html[dir="ltr"]' in CSS and 'html[dir="rtl"]' in CSS
 assert 'flex-flow:row wrap!important' in CSS
def test_card_widths_are_content_sized_and_responsive():
 assert 'flex:0 1 184px!important' in CSS
 assert '@media(max-width:767px)' in CSS and 'flex:0 1 150px!important' in CSS and 'max-width:150px!important' in CSS
def test_cleanup_removes_enhanced_inline_flex():
 for token in ('removeProperty("display")','removeProperty("flex-wrap")','removeProperty("justify-content")'): assert token in JS
def test_cache_version_bumped():
 assert 'qorg.desktop.home.v249' in JS and 'version:"2.4.14"' in JS
