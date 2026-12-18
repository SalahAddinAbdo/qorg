"""Source contracts for the opt-in metric-card/widget link."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[3]

def test_linked_metric_contract():
    schema = json.loads((ROOT / 'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields = {f.get('fieldname'): f for f in schema['fields']}
    assert fields['widget_definition']['options'] == 'Widget Definition'
    assert fields['description']['fieldtype'] == 'Small Text'
    source = (ROOT / 'qorg/experience/page_presentation.py').read_text()
    assert 'direct_rows = ' in source and 'linked_rows = ' in source
    assert 'combined.update(extra)' in source
    assert 'Widget Definition' in source

def test_linked_rendering_and_preview():
    js = (ROOT / 'public/js/experience_page_components.js').read_text()
    assert 'experience-linked-widget-metrics' in js
    assert "root.find('.experience-linked-widget-metrics,.experience-content-widgets').prop('hidden', !visibility.configured)" in js
    runtime = (ROOT / 'qorg/experience/widget_runtime.py').read_text()
    assert 'KPI_DEFINITIONS' in runtime and 'Metric Cards' in runtime

def test_linked_card_placement_and_row_text():
    js = (ROOT / 'public/js/experience_page_components.js').read_text()
    assert "root.find('.mw-summary,.eb-metrics').first()" in js
    assert "closest('.eb-metrics')" in js
    source = (ROOT / 'qorg/experience/page_presentation.py').read_text()
    assert "'description': row.get('description') or ''" in source
    assert "'icon': row.get('icon')" in source
