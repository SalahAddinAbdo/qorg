from pathlib import Path
import json
ROOT = Path(__file__).resolve().parents[3]

def test_registered_work_source_and_validation():
    schema = json.loads((ROOT/'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields = {f['fieldname']:f for f in schema['fields']}
    assert fields['registered_indicator']['fieldtype'] == 'Select'
    assert 'registered_indicator' in schema['field_order']
    source = (ROOT/'qorg/experience/page_presentation.py').read_text()
    assert "'click_action': 'Filter My Work'" in source
    assert 'build_my_work(company=company' in source
    assert 'Registered indicators cannot select another source, owner restriction, or extra filters.' in source

def test_operational_route_preserved_and_duplicates_removed():
    js = (ROOT/'public/js/experience_page_components.js').read_text()
    page = (ROOT/'qorg/page/my_work_center/my_work_center.js').read_text()
    assert "root.trigger('qorg:work-filter'" in js
    assert "root.on('qorg:work-filter'" in page
    assert "audit['ready_for_native_card_retirement'] and resolved" in (ROOT/'qorg/experience/page_presentation.py').read_text()
