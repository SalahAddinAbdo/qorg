from pathlib import Path
import json
ROOT=Path(__file__).resolve().parents[2]
PUBLIC=ROOT.parent/'public'

def test_sections_and_rich_defaults():
    metadata=json.loads((ROOT/'doctype/experience_settings/experience_settings.json').read_text())
    fields={x['fieldname']:x for x in metadata['fields']}
    for prefix in ('executive','my_work','preview'):
        assert fields[prefix+'_page_sections']['options']=='Experience Page Section'
        assert fields[prefix+'_page_actions']['options']=='Workspace Presentation Action'
        assert fields[prefix+'_page_metrics']['options']=='Workspace Presentation Metric'
    shared=(PUBLIC/'js/experience_page_components.js').read_text()
    assert 'applySections(root, response.sections || [])' not in shared
    assert 'Fixed page layouts' in shared
    assert "'mode': 'extend'" in (ROOT/'experience/page_presentation.py').read_text()

def test_theme_and_preview():
    css=(PUBLIC/'css/experience_page_components.css').read_text()
    preview=(ROOT/'page/experience_preview/experience_preview.js').read_text()
    assert '[data-theme="dark"]' in css
    assert 'ep-preview-summary' in preview and 'ep-layout-select' in preview
    assert 'Local preview only. No settings are saved.' in preview
    assert 'checks.filter(c => !c.ok)' in preview
    assert 'data-page-section="KPI Cards"' in preview

def test_metric_scope_and_navigation():
    service=(ROOT/'experience/page_presentation.py').read_text()
    work=(ROOT/'page/my_work_center/my_work_center.js').read_text()
    assert 'validate_company(company, frappe.session.user)' in service
    assert "if row.get('filters'):" in service
    assert 'Number(providerCounts[c[0]] || 0)' in work
    assert 'data-work-index' in work
