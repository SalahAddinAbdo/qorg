from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
JS = (ROOT / "public/js/qorg_smart_desktop_v249.js").read_text()
CSS = (ROOT / "public/css/qorg_smart_desktop_v249.css").read_text()
HOOKS = (ROOT / "hooks.py").read_text()


def test_current_desktop_assets_are_the_only_hooked_desktop_assets():
    assert "qorg_smart_desktop_v249.js" in HOOKS
    assert "qorg_smart_desktop_v249.css" in HOOKS
    assert "qorg_smart_desktop_v246.js" not in HOOKS
    assert "qorg_smart_desktop_v246.css" not in HOOKS
    assert "qorg_smart_desktop_v244.js" not in HOOKS
    assert "qorg_smart_desktop_v244.css" not in HOOKS


def test_search_is_a_separate_full_width_grid_row():
    assert "qorg-home-search-row" in JS
    assert ".qorg-home-search-row{grid-area:search!important;width:100%}" in CSS
    assert ".qorg-home-search-row{grid-row:2!important}" in CSS


def test_masthead_structurally_groups_greeting_and_shortcuts():
    assert 'class="qorg-home-masthead"' in JS
    assert ".qorg-home-masthead{grid-column:1/-1;grid-row:1" in CSS
    assert "grid-template-columns:minmax(0,1fr) auto" in CSS
    assert ".qorg-home-masthead>.qorg-home-shortcuts{justify-self:end}" in CSS


def test_masthead_stacks_on_mobile():
    assert "@media(max-width:767px){.qorg-home-masthead{grid-template-columns:1fr" in CSS
    assert ".qorg-home-masthead>.qorg-home-shortcuts{justify-self:start}" in CSS


def test_search_delegates_to_frappe_native_search_widget_button():
    assert "#search-widget-button" in JS
    assert 'window.qorgSmartHeader?.openSearch?.()' in JS
    assert '?.click()' in JS
    assert "new AwesomeBar" not in JS
    assert "new frappe.search.AwesomeBar" not in JS
    assert "qorgAwesomeBarInstance" not in JS
    assert 'search_modal.modal("show")' not in JS
    assert 'querySelector(".qorg-home-search")?.addEventListener("click",nativeSearch)' in JS
    assert "searchShortcut" not in JS
    assert 'addEventListener("keydown"' not in JS


def test_native_tooltip_artifacts_are_removed():
    assert "body > .tooltip,.tooltip.show" in JS
    assert 'removeAttribute("data-toggle")' in JS
    assert 'removeAttribute("data-bs-toggle")' in JS


def test_runtime_version_and_cache_are_current():
    assert 'qorg.desktop.home.v249' in JS
    assert 'version:"2.4.12"' in JS
