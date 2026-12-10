import json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
API=(ROOT/'qorg/experience/workspace_presentation.py').read_text()
JS=(ROOT/'public/js/workspace_presentation_v235.js').read_text()
CSS=(ROOT/'public/css/workspace_presentation_v235.css').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
MIG=(ROOT/'qorg/experience/workspace_presentation_migration.py').read_text()
META=json.loads((ROOT/'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
def test_component_radius_is_shared():
 assert CSS.count('border-radius:var(--qorg-component-radius)!important') >= 3
def test_theme_gradient_and_custom_colors():
 for token in ('--qorg-brand-primary','--qorg-secondary-color','--qorg-sidebar-bg','--qorg-surface-bg'): assert token in CSS
 assert "item['custom_colors']=source=='Custom'" in API
 assert 'm.custom_colors?' in JS
def test_header_is_single_row_and_semantic_heading():
 assert 'flex-flow:row nowrap' in CSS and 'margin-bottom:var(--margin-sm,8px)' in CSS
 assert '<h2>${esc(d.title)}</h2>' in JS and '<h1>' not in JS
def test_metrics_spacing():
 assert '.qorg-wp-metrics{' in CSS and 'padding-top:1rem' in CSS
def test_owner_scope_metadata():
 fields={f['fieldname']:f for f in META['fields']}
 assert fields['only_my_records']['fieldtype']=='Check' and fields['only_my_records']['default']=='0'
def test_owner_scope_applies_to_count_and_click():
 assert "filters['owner']=frappe.session.user" in API
 assert "item=row.as_dict();item['filters']=filters" in API
def test_color_choices_are_simple():
 fields={f['fieldname']:f for f in META['fields']}
 assert fields['color_source']['options']=='Theme Colors\nCustom'
 assert "row.color_source='Theme Colors'" in MIG
def test_v235_registered():
 assert 'workspace_presentation_v235.js' in HOOKS and 'workspace_presentation_v235.css' in HOOKS
 assert 'migrate_workspace_presentations_v235' in HOOKS
