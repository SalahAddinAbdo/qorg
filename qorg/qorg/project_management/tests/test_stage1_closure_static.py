from pathlib import Path
ROOT=Path(__file__).parents[3]

def test_layout_reconciliation_is_final():
    text=(ROOT/'hooks.py').read_text()
    end=text.rfind('_qorg_lifecycle_hooks.append(_qorg_final_layout_reconciliation)')
    project=text.rfind('provision_project_insights')
    employee=text.rfind('provision_employee_insights')
    assert end > project and end > employee

def test_runtime_readiness_script_is_present():
    script=Path(__file__).parents[1]/'runtime'/'readiness_check.py'
    text=script.read_text()
    assert 'REQUIRED_FIELDS' in text and 'Commitment Ledger' in text

def test_core_team_assignment_is_not_opened_as_standalone_node():
    registry=(ROOT/'qorg'/'document_cycles'/'registry.py').read_text()
    assert '("Project", "Project Core Team Assignment", "parent")' in registry
    assert '{"doctype": "Project Core Team Assignment"' not in registry
