"""Source contracts for the shared presentation renderer (not browser acceptance)."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[3]

def test_width_setting_and_backend_contract():
    fields = json.loads((ROOT / 'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())['fields']
    width = next(f for f in fields if f['fieldname'] == 'display_width')
    assert width['options'] == 'Half Width\nFull Width'
    backend = (ROOT / 'qorg/experience/page_presentation.py').read_text()
    assert "'display_width': 'Full Width' if row.get('display_width') == 'Full Width' else 'Half Width'" in backend

def test_width_responsive_and_ordered_rendering():
    js = (ROOT / 'public/js/experience_page_components.js').read_text()
    css = (ROOT / 'public/css/experience_page_components.css').read_text()
    assert "widget.display_width === 'Full Width'" in js
    assert 'grid-column:1/-1' in css
    assert 'metricsInsertionAnchor = container' in js
    assert 'mainEndInsertionAnchor = container' in js

def test_failure_is_visible_and_retryable():
    js = (ROOT / 'public/js/experience_page_components.js').read_text()
    assert 'experience-presentation-error' in js
    assert "() => mount(root, page, {...options, prefetched: null})" in js
    assert 'requests.get(element) !== token || !element.isConnected' in js

def test_empty_data_views_have_explicit_state():
    js = (ROOT / 'public/js/experience_page_components.js').read_text()
    assert 'Array.isArray(widget.rows)' in js
    assert 'No data available for the selected filters.' in js
    assert 'container.append(panel);\n                    return;' in js
