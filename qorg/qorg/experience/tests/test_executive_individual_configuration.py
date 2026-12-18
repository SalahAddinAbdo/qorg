"""Executive registered KPI schema and per-row configuration contract."""
from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[3]
LABELS={'Active Projects','Open Purchase Orders','Outstanding Sales Invoices','Open Asset Incidents','Pending Travel Settlements','Open Training Follow-ups'}

def test_registered_kpis_selectable():
    schema=json.loads((ROOT/'qorg/doctype/workspace_presentation_metric/workspace_presentation_metric.json').read_text())
    fields={f['fieldname']:f for f in schema['fields']}
    assert LABELS.issubset(set(fields['registered_indicator']['options'].splitlines()))
    assert '!doc.registered_indicator' in fields['doctype_name']['mandatory_depends_on']

def test_individual_mode_and_source():
    source=(ROOT/'qorg/experience/page_presentation.py').read_text()
    assert "if page == 'executive-brief' and configured_metrics_visible:" in source
    assert 'metric = _count(definition, company, user=frappe.session.user)' in source
    assert 'seen_executive.add(name)' in source
    assert "if native_metrics_visible and switches.get('executive_show_metrics', True):" in source
    assert 'Registered indicator is not supported on this page.' in source
