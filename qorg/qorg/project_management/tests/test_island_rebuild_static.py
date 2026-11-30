from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_island_entries_and_vue_fields():
    build=(ROOT.parent/'islands'/'build.js').read_text()
    provision=(Path(__file__).parents[1]/'island_provisioning.py').read_text()
    for name in ('qorg.project_finance','qorg.document_cycles','qorg.employee_workload'):
        assert name in build and name in provision
def test_temporary_html_assets_are_retired():
    assert not (ROOT/'public/js/project_insights.js').exists()
    assert not (ROOT/'public/js/employee_project_insights.js').exists()
    assert not (ROOT/'public/css/project_insights.css').exists()
    text=(Path(__file__).parents[1]/'island_provisioning.py').read_text()
    assert 'TEMPORARY_FIELDS' in text and 'frappe.delete_doc' in text
