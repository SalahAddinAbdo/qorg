import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]
DOMAIN=ROOT/"qorg/employee_mobility"

def test_local_import_modules_exist():
 files={"qorg.qorg.employee_mobility."+p.stem for p in DOMAIN.glob("*.py") if p.stem!="__init__"}
 for path in DOMAIN.glob("*.py"):
  tree=ast.parse(path.read_text())
  for node in ast.walk(tree):
   if isinstance(node,ast.ImportFrom) and node.module and node.module.startswith("qorg.qorg.employee_mobility"):
    assert node.module in files or node.module=="qorg.qorg.employee_mobility",(path,node.module)

def test_notification_fields_match_frappe_v16_contract():
 helper=(DOMAIN/"notify_setup.py").read_text()
 for token in ("condition_type", "value_changed", "date_changed", "datetime_changed", "days_in_advance", "minutes_offset", "message_type", "receiver_by_document_field", "receiver_by_role"):
  assert token in helper
 fleet=(DOMAIN/"fleet_notify.py").read_text()
 assert '"event": "Minutes After"' in fleet and '"minutes_offset": 10' in fleet
 assert '"datetime_changed": "planned_return"' in fleet
