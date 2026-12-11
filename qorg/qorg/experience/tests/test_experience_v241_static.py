from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
DJS=(ROOT/'public/js/qorg_smart_desktop_v242.js').read_text()
DCSS=(ROOT/'public/css/qorg_smart_desktop_v242.css').read_text()
WJS=(ROOT/'public/js/workspace_presentation_v236.js').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def test_new_assets_registered_only():
 assert 'qorg_smart_desktop_v242.js' in HOOKS and 'qorg_smart_desktop_v242.css' in HOOKS
 assert 'workspace_presentation_v236.js' in HOOKS and 'workspace_presentation_v236.css' in HOOKS
 assert 'qorg_smart_desktop_v240' not in HOOKS and 'workspace_presentation_v235' not in HOOKS
def test_redundant_visible_headings_removed():
 assert 'qorg-home-eyebrow' not in DJS and 'qorg-home-section__head' not in DJS
 assert 'qorg-home-applications-title' not in DJS and 'qorg-home-actions-title' not in DJS
def test_greeting_has_small_context_line():
 assert 'dateLabel()' in DJS and 'Intl.DateTimeFormat' in DJS
 assert 'o.showCompany?org' in DJS
def test_search_is_wide_and_theme_shaped():
 assert 'min-height:56px' in DCSS and 'width:100%' in DCSS
 assert '--qorg-desk-field-radius' in DCSS and 'KeyboardEvent("keydown"' in DJS
def test_shortcut_radius_uses_button_setting():
 assert 'border-radius:var(--qorg-desk-button-radius' in DCSS
def test_responsive_breakpoints_cover_small_screens():
 for value in ('max-width:1050px','max-width:767px','max-width:390px'): assert value in DCSS
def test_desktop_uses_cache_and_pending_state_to_avoid_old_ui_flash():
 assert 'sessionStorage.getItem(CACHE_KEY)' in DJS and 'qorg-home-pending' in DCSS
 assert 'sessionStorage.setItem(CACHE_KEY' in DJS
def test_workspace_mount_retries_without_refresh():
 assert 'new MutationObserver' in WJS and 'retries++<40' in WJS
 assert 'setTimeout(schedule,50)' in WJS and 'frappe.router?.on?.("change"' in WJS
def test_workspace_payload_cache_renders_immediately_on_return():
 assert 'payloadCache=new Map()' in WJS and 'if(cached)mount(host,cached)' in WJS
