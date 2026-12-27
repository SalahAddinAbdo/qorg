from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
JS = (ROOT / 'public/js/workspace_presentation_v239.js').read_text(encoding='utf-8')
CSS = (ROOT / 'public/css/workspace_presentation_v239.css').read_text(encoding='utf-8')

def test_workspace_metric_filters_apply_to_list_and_report():
    shared = (ROOT/'public/js/experience_page_components.js').read_text()
    assert 'renderConfigured' in JS
    assert 'frappe.route_options = {...destination.filters};' in shared
    assert "frappe.set_route('List', destination.target)" in shared
    assert "frappe.set_route('query-report', destination.target)" in shared
    assert "case 'Open Workspace'" in shared
    assert 'if (!item || item.unavailable) return null' in shared

def test_workspace_header_uses_logical_direction_alignment():
    for token in ('direction:inherit', 'text-align:start', 'margin-inline-start:auto', 'margin-inline-end:0'):
        assert token in CSS
    assert '.qorg-wp-icon{order:0}' in CSS
    assert '.qorg-wp-identity>div{order:1}' in CSS
