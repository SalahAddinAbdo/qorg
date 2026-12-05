import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_runtime_preflight_is_read_only_and_protected():
 s=(ROOT/"enterprise_foundation/runtime_preflight.py").read_text();ast.parse(s);assert 'frappe.only_for("System Manager")' in s and "build_settings_reconciliation_report" in s
 assert "insert(" not in s and "save(" not in s and "delete(" not in s
def test_acceptance_runner_has_required_gates():
 s=(ROOT.parent/"scripts/run_settings_v14_acceptance.sh").read_text()
 for token in ("backup --with-files"," migrate","build --app qorg","run-tests","runtime_preflight.run_settings_runtime_preflight"," doctor"):assert token in s
def test_runtime_and_rollback_documents_exist():
 for n in ("RUNTIME_ACCEPTANCE_CHECKLIST.md","DEPLOYMENT_AND_ROLLBACK.md"):assert (ROOT.parent/n).exists()
