import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
JS=(ROOT/'public/js/workspace_presentation_v233.js').read_text()
CSS=(ROOT/'public/css/workspace_presentation_v233.css').read_text()
API=(ROOT/'qorg/experience/workspace_presentation.py').read_text()
MIG=(ROOT/'qorg/experience/workspace_presentation_migration.py').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def meta(name):return json.loads((ROOT/'qorg/doctype'/name/(name+'.json')).read_text())
def test_all_icon_fields_use_native_icon_type():
 for n in ('workspace_presentation','workspace_presentation_action','workspace_presentation_metric'):
  icons=[f for f in meta(n)['fields'] if f['fieldname']=='icon'];assert icons and icons[0]['fieldtype']=='Icon'
def test_runtime_resolves_modern_v16_routes_server_side():
 assert 'get_workspace_key()' in JS and 'args: { route_key: workspace_key }' in JS
 assert 'route[0] === "Workspaces"' in JS and 'route[1] || null' in JS
 assert '_resolve_workspace(route_key)' in API and "fields=['name','label']" in API
 assert "'route'" not in API.split('def _resolve_workspace',1)[1].split('def _filters',1)[0]
 assert 'r[0]!=="workspace"' not in JS
def test_metrics_have_no_user_facing_json_or_route():
 fields={f['fieldname']:f for f in meta('workspace_presentation_metric')['fields']}
 assert fields['filters_json']['hidden']==1
 assert 'route' not in fields
 for n in ('filter_1_field','filter_1_operator','filter_1_value','filter_2_field','filter_2_operator','filter_2_value','click_action'):assert n in fields
def test_actions_use_explicit_links_and_only_advanced_route():
 fields={f['fieldname']:f for f in meta('workspace_presentation_action')['fields']}
 for n,o in (('document_type','DocType'),('report','Report'),('page','Page'),('workspace','Workspace')):assert fields[n]['fieldtype']=='Link' and fields[n]['options']==o
 assert 'Advanced Route' in fields['action_type']['options']
def test_count_is_permission_aware_and_aggregated():
 assert 'frappe.get_list' in API and "count(name) as value" in API
 assert 'frappe.db.count' not in API
def test_existing_json_and_actions_are_migrated():
 assert 'filters_json' in MIG and "filter_{idx}_field" in MIG
 assert "row.action_type='Advanced Route'" in MIG
 assert 'workspace_presentation_migration' in HOOKS
def test_versioned_assets_are_registered():
 assert '/assets/qorg/js/workspace_presentation_v233.js' in HOOKS
 assert '/assets/qorg/css/workspace_presentation_v233.css' in HOOKS
 assert 'workspace_presentation_v230' not in HOOKS
def test_responsive_and_theme_tokens_remain():
 for t in ('--qorg-wp-button-radius','--qorg-wp-card-radius','--qorg-wp-hover-lift','@media(max-width:900px)','@media(max-width:520px)'):assert t in CSS
