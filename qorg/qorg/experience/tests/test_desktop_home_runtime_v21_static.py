from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop_v223.js').read_text()
CSS=(ROOT/'public/css/qorg_smart_desktop_v223.css').read_text()

def test_actual_target_desktop_grid_is_supported():
    assert '.desktop-container > .icons-container > .icons' in JS
    assert '#page-desktop' in JS
    assert ':scope > a' in JS

def test_runtime_diagnostics_are_available():
    assert 'window.qorgSmartDesktop' in JS
    assert 'version: "2.2.3"' in JS
    for reason in ('desktop-grid-not-found','configuration-failed','disabled-in-settings','rendered'):
        assert reason in JS

def test_cleanup_restores_original_grid_and_root():
    assert 'replaceChild(movedGrid, gridPlaceholder)' in JS
    assert 'removeAttribute("data-qorg-home-root")' in JS
    assert 'classList.remove(ROOT_CLASS, "qorg-home-hide-navbar-search")' in JS

def test_search_uses_real_frappe_contracts():
    assert 'frappe.ui?.toolbar?.awesome_bar' in JS
    assert 'awesomeBar.show()' in JS
    assert 'frappe.ui?.keys?.trigger?.("ctrl+k")' in JS
    assert 'KeyboardEvent' not in JS

def test_api_failure_preserves_native_desktop():
    assert 'catch(() => null)' in JS
    assert 'configuration-failed' in JS

def test_css_is_balanced_and_responsive():
    assert 'grid-template-columns:minmax(0,1.65fr) minmax(300px,.85fr)' in CSS
    assert '@media (max-width:1050px)' in CSS
    assert '@media (max-width:767px)' in CSS
