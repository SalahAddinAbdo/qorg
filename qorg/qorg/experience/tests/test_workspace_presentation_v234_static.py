from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
API=(ROOT/'qorg/experience/workspace_presentation.py').read_text()
FORM=(ROOT/'qorg/doctype/workspace_presentation/workspace_presentation.js').read_text()
JS=(ROOT/'public/js/workspace_presentation_v234.js').read_text()
CSS=(ROOT/'public/css/workspace_presentation_v234.css').read_text()
HOOKS=(ROOT/'hooks.py').read_text()
def test_v16_route_shape():
 assert 'route[0] === "Workspaces"' in JS and 'route[1] || null' in JS
 assert "fields=['name','label']" in API and "fields=['name','label','route']" not in API
def test_v16_count_dict_syntax():
 assert "{'COUNT':'name','as':'value'}" in API
 assert 'count(name) as value' not in API
def test_metric_failure_is_isolated():
 assert 'except Exception:' in API and "item['unavailable']=1" in API
def test_child_row_control_receives_autocomplete_data():
 assert 'grid_rows_by_docname' in FORM and 'grid_row?.get_field?.(fieldname)' in FORM
 assert 'grid?.get_field' not in FORM and 'set_control_data' in FORM
def test_filter_options_are_available():
 assert 'filterable_fields' in FORM and 'frappe.model.with_doctype' in FORM
 assert 'Section Break' in FORM and 'Document ID' in FORM
def test_white_header_title():
 assert '.qorg-wp-header .qorg-wp-identity h1' in CSS and 'color:#fff!important' in CSS
def test_new_assets_registered():
 assert 'workspace_presentation_v234.js' in HOOKS and 'workspace_presentation_v234.css' in HOOKS
 assert 'workspace_presentation_v232' not in HOOKS
def test_native_workspace_navigation():
 assert 'frappe.set_route("Workspaces", workspace)' in JS
