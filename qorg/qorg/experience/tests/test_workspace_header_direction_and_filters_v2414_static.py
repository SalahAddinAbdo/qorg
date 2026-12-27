from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
JS = (ROOT / 'public/js/workspace_presentation_v239.js').read_text(encoding='utf-8')
CSS = (ROOT / 'public/css/workspace_presentation_v239.css').read_text(encoding='utf-8')

def test_workspace_metric_filters_apply_to_list_and_report():
    assert 'frappe.route_options=filters;frappe.set_route("List",r)' in JS
    assert 'frappe.route_options=filters;frappe.set_route("query-report",r)' in JS
    assert 'm==="Open Workspace"' in JS
    assert 'b.dataset.mode==="No Action"' in JS

def test_workspace_header_uses_logical_direction_alignment():
    for token in ('direction:inherit', 'text-align:start', 'margin-inline-start:auto', 'margin-inline-end:0'):
        assert token in CSS
    assert '.qorg-wp-icon{order:0}' in CSS
    assert '.qorg-wp-identity>div{order:1}' in CSS
