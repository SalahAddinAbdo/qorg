from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
JS = (ROOT / "public/js/qorg_smart_desktop_v223.js").read_text(encoding="utf-8")
CSS = (ROOT / "public/css/qorg_smart_desktop_v223.css").read_text(encoding="utf-8")
HOOKS = (ROOT / "hooks.py").read_text(encoding="utf-8")

def test_assets_are_registered_once():
    assert HOOKS.count("/assets/qorg/js/qorg_smart_desktop_v223.js") == 1
    assert HOOKS.count("/assets/qorg/css/qorg_smart_desktop_v223.css") == 1

def test_home_owns_one_native_shell_and_reuses_apps_grid():
    for token in ("qorg-native-home-v2", "qorg-home-shell", "qorg-home-app-grid-placeholder", "movedGrid.parentNode.insertBefore", "replaceChild(movedGrid, gridPlaceholder)"):
        assert token in JS
    assert "document.body.innerHTML" not in JS
    assert "replaceChildren" not in JS

def test_home_reuses_native_frappe_controls_and_permission_aware_data():
    for token in ("get_effective_experience", "config.quick_actions", "config.attention", "frappe.ui?.toolbar?.awesome_bar", "Ctrl K"):
        assert token in JS

def test_home_is_responsive_accessible_and_theme_aware():
    for token in ("@media (max-width:1050px)", "@media (max-width:767px)", "prefers-reduced-motion", "focus-visible", "margin-inline", "data-backdrop", "data-strength"):
        assert token in CSS

def test_home_prevents_duplicate_shells_and_cleans_routes():
    assert "document.getElementById(SHELL_ID)" in JS
    assert "function cleanup()" in JS
    assert "frappe.router?.on?.(\"change\"" in JS
    assert "data-qorg-home-root" in CSS

def test_cleanup_reverses_all_grid_mutations():
    assert 'classList.remove("qorg-home-app-grid")' in JS
    assert 'classList.remove("qorg-home-app-card")' in JS

def test_native_rerendered_grid_is_preferred_over_owned_grid():
    native_index = JS.index("if (nativeGrid) return nativeGrid")
    owned_index = JS.index("if (scope === document && movedGrid")
    assert native_index < owned_index

def test_api_failure_preserves_native_apps():
    assert 'catch(() => null)' in JS
    assert 'if (!config)' in JS and 'configuration-failed' in JS

def test_quick_actions_use_frappe_new_doc():
    assert 'data-doctype=' in JS
    assert 'frappe.new_doc(doctype)' in JS
