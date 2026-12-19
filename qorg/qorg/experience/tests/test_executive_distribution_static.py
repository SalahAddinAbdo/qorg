from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
def test_chart_uses_numeric_data_and_not_synthetic_history():
    backend=(ROOT/'experience/executive_brief.py').read_text()
    frontend=(ROOT/'page/executive_brief/executive_brief.js').read_text()
    assert '"value": metric.get("value", 0)' in backend
    assert 'Number.isFinite(Number(x.value))' in frontend
    assert 'Current indicator distribution' in frontend
    assert 'Number.isFinite(Number(x.value))' in frontend

def test_company_scope_is_not_dropped_for_extra_cards():
    service=(ROOT/'experience/page_presentation.py').read_text()
    client=Path(__file__).resolve().parents[3]/'public/js/experience_page_components.js'
    assert 'validate_company(company, frappe.session.user)' in service
    assert "'scope_notice':" in service
    assert 'company: options.company || null' in client.read_text()

def test_analytics_enabled_by_default_for_new_sites():
    d=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    assert next(f for f in d['fields'] if f['fieldname']=='executive_show_analytics')['default']=='1'
