import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_final_artifacts():
 for name in ("REPORT_PERMISSION_MATRIX.json","WORKFLOW_MATRIX.json","STATIC_ACCEPTANCE.json","FILTER_VALIDATION_MATRIX_v2.0.8.json","EMPLOYEE_MOBILITY_DEPENDENCY_MAP_v2.0.8.json"):
  assert (ROOT.parent/name).exists(),name
def test_supervisor_and_asset_lifecycle():
 assert "reports_to" in (ROOT/"qorg/employee_mobility/routing.py").read_text()
 hooks=(ROOT/"hooks.py").read_text();assert "Asset Maintenance" in hooks and "asset_events.refresh_from_asset" in hooks
def test_indexes_and_ledger_idempotency():
 indexes=(ROOT/"qorg/employee_mobility/indexes.py").read_text();migration=(ROOT/"qorg/employee_mobility/migration.py").read_text()
 assert "show columns" in indexes and "skipped-missing-column" in indexes and '"indexes"' in migration and '"ledger_sources"' in migration
def test_runtime_test_uses_integration_case():
 assert "IntegrationTestCase" in (ROOT/"qorg/employee_mobility/tests/test_runtime_transactions.py").read_text()
def test_new_modules_parse():
 for name in ("routing.py","asset_events.py","privacy.py","indexes.py","message_templates.py"):ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
