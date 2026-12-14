from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_default_and_access_contract():
    settings=(ROOT/'experience/page_configuration.py').read_text()
    service=(ROOT/'experience/page_presentation.py').read_text()
    assert '"executive_show_analytics": 1' in settings
    assert 'effective_page_settings(page)' in service
    assert "frappe.throw('Page is disabled', frappe.PermissionError)" in service
    assert "'System Manager' not in frappe.get_roles" in service

def test_company_and_report_fail_closed():
    service=(ROOT/'experience/page_presentation.py').read_text()
    assert "if not company and page in ('my-work-center', 'executive-brief')" in service
    assert "if row.get('filters'):" in service
    assert "action = 'No Action'" in service
    for page,fragment in [('my_work_center','company: data.company || null'),('experience_preview','company: page.fields_dict.company?.get_value() || null'),('executive_brief','company: selectedCompany')]:
        assert fragment in (ROOT/f'page/{page}/{page}.js').read_text()

def test_dark_theme_metric_colors():
    js=(ROOT.parent/'public/js/experience_page_components.js').read_text()
    assert 'dark ? item.dark_colors : item.light_colors' in js
