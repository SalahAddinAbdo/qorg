import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/qorg_smart_desktop_v242.js').read_text()
CSS=(ROOT/'public/css/qorg_smart_desktop_v242.css').read_text()
SERVICE=(ROOT/'qorg/experience/home_service.py').read_text()
DEFAULTS=(ROOT/'qorg/experience/desktop_home_defaults.py').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
META=json.loads((ROOT/'qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json').read_text())
def fields(): return {f['fieldname']:f for f in META['fields']}
def test_asset_version():
 assert 'qorg_smart_desktop_v242.js' in HOOKS and 'qorg_smart_desktop_v242.css' in HOOKS
 assert 'qorg_smart_desktop_v241' not in HOOKS
def test_shortcut_table_is_independent_and_create_only():
 f=fields()['desktop_home_shortcuts'];assert f['fieldtype']=='Table' and f['options']=='Q Org Quick Create Item'
 assert f['label']=='Desktop Create Shortcuts' and f['depends_on']=='desktop_home_show_quick_actions'
def test_shortcut_fields_all_have_effects():
 for token in ('row.get("enabled")','row.get("reference_doctype")','row.get("display_label")','row.get("description")','row.get("menu_group")','row.get("icon")','row.get("sequence")','row.get("is_favorite")'): assert token in SERVICE
 assert 'title="${escape(item.description' in JS and 'data-group="${escape(item.group' in JS
def test_shortcut_limit_is_single_source_and_clamped():
 assert 'settings.get("desktop_home_quick_action_limit")' in SERVICE
 assert '_desktop_shortcuts()' in SERVICE and '_desktop_shortcuts(8)' not in SERVICE
 assert 'shortcutLimit:number(s.desktop_home_quick_action_limit,6,1,12)' in JS
def test_all_appearance_settings_have_runtime_effect():
 for token in ('data-layout="${escape(o.layout.toLowerCase())}"','data-backdrop="${escape(o.backdrop.toLowerCase())}"','data-strength="${escape(o.strength.toLowerCase())}"'): assert token in JS
 for token in ('data-layout="compact"','data-backdrop="aurora"','data-backdrop="mesh"','data-backdrop="none"','data-strength="subtle"','data-strength="bold"'): assert token in CSS
def test_photo_off_hides_avatar():
 assert 'photo=!o.showPhoto?""' in JS
def test_visibility_and_counts_are_wired():
 for setting in ('desktop_home_enabled','desktop_home_show_company','desktop_home_show_search','desktop_home_hide_navbar_search','desktop_home_show_attention','desktop_home_metric_limit','desktop_home_show_quick_actions','desktop_home_app_columns','desktop_home_tablet_columns','desktop_home_mobile_columns'): assert setting in JS
def test_defaults_are_consistent_and_v3():
 assert 'DEFAULTS_VERSION = 3' in DEFAULTS and '"desktop_home_app_columns": 5' in DEFAULTS
