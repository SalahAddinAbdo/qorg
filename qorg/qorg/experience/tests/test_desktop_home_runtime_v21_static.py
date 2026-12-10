from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop.js').read_text()

def test_no_deprecated_route_or_dom_polling_contract():
    assert 'location.pathname' not in JS
    assert 'requestAnimationFrame(()=>requestAnimationFrame' in JS
    assert 'desktop_screen' in JS

def test_structural_grid_fallback_does_not_depend_on_one_css_class():
    assert 'KNOWN_GRID_SELECTORS' in JS
    assert 'a[href], button[data-route]' in JS
    assert 'counts.set(node' in JS

def test_api_failure_preserves_native_desktop():
    assert 'catch(() => null)' in JS
    assert 'if (!config || token !== generation) return;' in JS
    assert 'grid.hidden = true' in JS
    assert JS.index('if (!config || token !== generation) return;') < JS.index('grid.hidden = true')

def test_cleanup_restores_native_grid():
    assert 'active.sourceGrid.hidden = false' in JS
    assert 'removeAttribute("data-qorg-home-root")' in JS
    assert 'classList.remove(ROOT_CLASS,"qorg-home-hide-navbar-search")' in JS

def test_legacy_desktop_icons_are_first_class_inputs():
    assert 'a.desktop-icon' in JS
    assert 'anchor.dataset.logo' in JS
    assert 'anchor.dataset.icon' in JS
    assert 'desktop-icon-name' in JS

def test_late_loaded_legacy_desktop_has_targeted_fallback():
    assert 'enhanceRenderedDesktopFallback' in JS
    assert 'frappe.after_ajax' in JS
    assert 'MutationObserver' not in JS
