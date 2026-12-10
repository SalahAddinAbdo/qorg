from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop.js').read_text()
CSS=(ROOT/'public/css/qorg_smart_desktop.css').read_text()
HOOKS=(ROOT/'hooks.py').read_text()

def test_assets_registered_once():
    assert HOOKS.count('/assets/qorg/js/qorg_smart_desktop.js') == 1
    assert HOOKS.count('/assets/qorg/css/qorg_smart_desktop.css') == 1

def test_frappe_v16_desktop_lifecycle_is_primary_entrypoint():
    assert 'desktop_screen' in JS
    assert 'payload?.desktop' in JS
    assert 'desktopRoot(desktop)' in JS
    assert 'MutationObserver' not in JS

def test_native_apps_are_derived_from_rendered_permission_aware_desktop():
    assert 'appAnchors(root)' in JS
    assert 'appsFromGrid(grid)' in JS
    assert 'sourceGrid(root)' in JS
    assert 'grid.hidden = true' in JS
    assert 'active.sourceGrid.hidden = false' in JS

def test_home_is_idempotent_and_route_safe():
    assert 'generation' in JS
    assert 'function cleanup()' in JS
    assert 'frappe.router?.on?.("change"' in JS
    assert 'document.getElementById(SHELL_ID)?.remove()' in JS

def test_reference_inspired_features_are_native_and_responsive():
    for token in ('qorg-home-welcome','qorg-home-metrics__grid','qorg-home-actions__grid','qorg-home-app-grid','prefers-reduced-motion','@media (max-width:767px)'):
        assert token in CSS
    for token in ('config?.attention','config?.quick_actions','.search-bar input','frappe.new_doc'):
        assert token in JS
