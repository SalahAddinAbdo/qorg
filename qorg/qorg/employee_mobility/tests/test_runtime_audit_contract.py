import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]
AUDIT=ROOT/"qorg/employee_mobility/audit.py"
def test_runtime_audit_is_read_only_and_complete():
 text=AUDIT.read_text()
 for token in ("REQUIRED_DOCTYPES","REQUIRED_REPORTS","REQUIRED_NOTIFICATIONS","REQUIRED_WORKFLOWS","REQUIRED_TEMPLATES","REQUIRED_FIELDS","`tabTime Permission Ledger`","read_only"):
  assert token in text
 for forbidden in (".insert(",".save(","delete_doc(","db.set_value(","db.commit("):
  assert forbidden not in text
def test_runtime_audit_python_parses():
 ast.parse(AUDIT.read_text())
