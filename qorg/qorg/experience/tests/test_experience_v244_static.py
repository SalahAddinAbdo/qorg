import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
DJS=(ROOT/'public/js/qorg_smart_desktop_v249.js').read_text()
DCSS=(ROOT/'public/css/qorg_smart_desktop_v249.css').read_text()
WJS=(ROOT/'public/js/workspace_presentation_v239.js').read_text()
SERVICE=(ROOT/'qorg/experience/home_service.py').read_text()
SETTINGS_JS=(ROOT/'qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.js').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
SETTINGS=json.loads((ROOT/'qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json').read_text())
SHORTCUT=json.loads((ROOT/'qorg/doctype/q_org_desktop_shortcut/q_org_desktop_shortcut.json').read_text())
def test_assets_are_unique_and_versioned():
 for name in ('qorg_smart_desktop_v249.js','qorg_smart_desktop_v249.css','workspace_presentation_v239.js','workspace_presentation_v239.css'): assert name in HOOKS
 for name in ('qorg_smart_desktop_v244.js','workspace_presentation_v237.js'): assert name not in HOOKS
def test_shortcut_schema_matches_runtime_actions():
 options={f['fieldname']:f for f in SHORTCUT['fields']}['action_type']['options']
 for action in ('New Document','Open List','Open Page','Open Report','Open Workspace'): assert action in options and action in SERVICE and action in DJS
def test_permission_checks_reuse_existing_qorg_native_helpers():
 assert '_is_page_permitted(reference)' in SERVICE
 assert '_get_permitted_report(reference)' in SERVICE
 assert 'frappe.has_permission("Workspace", "read", doc=workspace)' in SERVICE
def test_search_delegates_to_native_frappe_search_widget():
 assert 'window.qorgSmartHeader?.openSearch?.()' in DJS
 assert '#search-widget-button' in DJS
 assert 'new AwesomeBar' not in DJS
 assert 'new frappe.search.AwesomeBar' not in DJS
 assert 'qorgAwesomeBarInstance' not in DJS
 assert 'search_modal.modal("show")' not in DJS

def test_first_paint_is_not_blocked_by_api():
 assert 'mount(ctx,cached()||provisional())' in DJS and 'await configuration()' in DJS
def test_workspace_mount_handles_v16_multisegment_routes():
 assert 'const routeKey=r[r.length-1]' in WJS
 assert 'if(!r.length||blocked.has(r[0]))return[]' in WJS
 assert 'MutationObserver' in WJS and 'n<80' in WJS
def test_centered_launcher_and_breakpoints():
 assert 'justify-content:center!important' in DCSS and 'flex-wrap:wrap!important' in DCSS
 for bp in ('max-width:1050px','max-width:767px','max-width:390px'): assert bp in DCSS
def test_settings_cache_is_invalidated_after_save():
 assert 'sessionStorage.removeItem("qorg.desktop.home.v244")' in SETTINGS_JS
def test_settings_table_and_dependencies_are_correct():
 f={x['fieldname']:x for x in SETTINGS['fields']}
 assert f['desktop_home_shortcuts']['options']=='Q Org Desktop Shortcut'
 assert f['desktop_home_shortcuts']['depends_on']=='eval:doc.desktop_home_enabled && doc.desktop_home_show_quick_actions'
 assert f['desktop_home_quick_action_limit']['depends_on']=='eval:doc.desktop_home_enabled && doc.desktop_home_show_quick_actions'
