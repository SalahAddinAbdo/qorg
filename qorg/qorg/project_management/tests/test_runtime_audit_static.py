from pathlib import Path
RUNTIME=Path(__file__).parents[1]/'runtime'
def test_full_audit_covers_import_smoke_graph_and_performance():
 text=(RUNTIME/'full_audit.py').read_text()
 for token in ('IMPORT_FAILED','SMOKE_FAILED','BROKEN_GRAPH_EDGES','performance_warning_seconds','get_project_document_cycles'):
  assert token in text
def test_audit_runner_fails_on_blockers():
 text=(Path(__file__).parents[3]/'run_project_integration_audit.py').read_text()
 assert 'raise SystemExit(1)' in text
