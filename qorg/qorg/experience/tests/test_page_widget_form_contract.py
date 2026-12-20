"""Page card form integration and backward-compatibility source checks."""
from pathlib import Path
import json

ROOT = Path(__file__).resolve().parents[3]

def test_card_form_uses_existing_child_table():
    js = (ROOT / 'qorg/doctype/experience_settings/experience_settings.js').read_text()
    assert 'frm.set_query("widget_definition", table' in js
    assert 'frappe.db.get_value("Widget Definition"' in js
    assert 'frappe.model.set_value(cdt, cdn, "doctype_name"' in js
    schema = json.loads((ROOT / 'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields = {f.get('fieldname'): f for f in schema['fields']}
    assert fields['widget_definition']['fieldtype'] == 'Link'
    assert fields['description']['fieldtype'] == 'Small Text'

def test_direct_cards_keep_existing_source():
    source = (ROOT / 'qorg/experience/page_presentation.py').read_text()
    assert "direct_rows = [r for r in rows if not r.get('widget_definition')]" in source
    assert 'build_metric_rows(direct_rows, limit=len(direct_rows))' in source
    assert 'combined.update(extra)' in source

def test_placement_and_source_fields():
    schema=json.loads((ROOT/'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields={f.get('fieldname'):f for f in schema['fields']}
    assert 'Before Main Content' in fields['display_placement']['options']
    page=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert "'placement': row.get('display_placement')" in page
    renderer=(ROOT/'public/js/experience_page_components.js').read_text()
    assert 'groups.get(placement)' in renderer
    assert "placement === 'Before Main Content'" in renderer
