import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

def test_existing_child_tables_reused():
    data = json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    fields = {f['fieldname']:f for f in data['fields']}
    for prefix in ('executive','my_work','preview'):
        assert fields[f'{prefix}_page_actions']['options'] == 'Workspace Presentation Action'
        assert fields[f'{prefix}_page_metrics']['options'] == 'Workspace Presentation Metric'
    assert len(data['field_order']) == len(set(data['field_order']))
    assert set(data['field_order']) == set(fields)

def test_extend_contract_and_no_technical_widget_mutation():
    p = ROOT/'experience/page_presentation.py'
    text = p.read_text()
    assert "'mode': 'extend'" in text
    assert "Advanced Route" in text
    assert 'frappe.db.set_value("Widget Definition"' not in text
