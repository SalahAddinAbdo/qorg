import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_work_content_binding_schema():
    settings=json.loads((ROOT/'qorg/doctype/experience_settings/experience_settings.json').read_text())
    widget=json.loads((ROOT/'qorg/doctype/widget_definition/widget_definition.json').read_text())
    assert any(f.get('fieldname')=='my_work_content' for f in settings['fields'])
    assert any(f.get('fieldname')=='work_provider_key' for f in widget['fields'])
def test_my_work_opt_in_and_sections():
    backend=(ROOT/'qorg/experience/my_work.py').read_text()
    frontend=(ROOT/'qorg/page/my_work_center/my_work_center.js').read_text()
    ast.parse(backend)
    assert 'configured_rows_present' in backend
    assert 'work_content_managed' in frontend
    assert "workSections[p] === 'My Responsibilities'" in frontend
    assert "workSections[p] === 'Needs Attention'" in frontend
    assert "workSections[p] === 'More Work Categories'" in frontend
    assert '<section class="mw-more"' not in frontend
