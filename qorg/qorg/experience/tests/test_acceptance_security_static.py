from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_default_and_access_contract():
    settings=(ROOT/'experience/page_configuration.py').read_text()
    service=(ROOT/'experience/page_presentation.py').read_text()
    assert 'result["executive_show_analytics"] = False' in settings
    assert 'effective_page_settings(page)' in service
    assert "frappe.throw('Page is disabled', frappe.PermissionError)" in service
    assert "'System Manager' not in frappe.get_roles" in service

def test_company_and_report_fail_closed():
    service=(ROOT/'experience/page_presentation.py').read_text()
    assert 'validate_company(company, frappe.session.user)' in service
    assert 'Report metrics do not support card record filters' in service
    assert "'scope_notice':" in service
    for page,fragment in [('my_work_center','company: initialCompany'),('experience_preview','company: page.fields_dict.company?.get_value() || null'),('executive_brief','company: selectedCompany')]:
        assert fragment in (ROOT/f'page/{page}/{page}.js').read_text()
    work=(ROOT/'page/my_work_center/my_work_center.js').read_text()
    assert 'initialPresentation && company === initialCompany' in work

def test_dark_theme_metric_colors():
    js=(ROOT.parent/'public/js/experience_page_components.js').read_text()
    assert "'--mw-metric-light-1'" in js and "'--mw-metric-dark-1'" in js
