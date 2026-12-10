from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop_v223.js').read_text()
CSS=(ROOT/'public/css/qorg_smart_desktop_v223.css').read_text()
HOOKS=(ROOT/'hooks.py').read_text()

def test_versioned_assets_are_unique_and_old_urls_retired():
    assert HOOKS.count('/assets/qorg/js/qorg_smart_desktop_v223.js')==1
    assert HOOKS.count('/assets/qorg/css/qorg_smart_desktop_v223.css')==1
    assert 'qorg_smart_desktop_v220.js' not in HOOKS
    assert 'qorg_smart_desktop.css' not in HOOKS

def test_search_uses_real_frappe_interfaces_not_synthetic_keyboard_events():
    assert 'frappe.ui?.toolbar?.awesome_bar' in JS
    assert 'awesomeBar.show()' in JS
    assert '.desktop-navbar .search-bar' in JS
    assert 'KeyboardEvent' not in JS

def test_balanced_desktop_layout_contract():
    for token in ('grid-template-columns:minmax(0,1.65fr) minmax(300px,.85fr)','grid-template-columns:repeat(2,minmax(0,1fr))','grid-column:1/-1','width:min(100%,1360px)','min-height:160px'):
        assert token in CSS

def test_apps_are_horizontal_on_desktop_and_responsive_on_mobile():
    assert '.qorg-home-app-card { display:flex!important; align-items:center' in CSS
    assert '@media (max-width:1050px)' in CSS
    assert '@media (max-width:767px)' in CSS
    assert '@media (max-width:420px)' in CSS

def test_runtime_version_matches_asset_version():
    assert 'version: "2.2.3"' in JS
    assert 'dataset.qorgSmartDesktop = "2.2.3"' in JS
