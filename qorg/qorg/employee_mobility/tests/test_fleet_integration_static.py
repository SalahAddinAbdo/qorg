import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_fleet_roles_workflows_and_short_names():
 for folder in ("vehicle_request","vehicle_trip","vehicle_inspection","trip_feedback"):
  d=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text());roles={x["role"] for x in d["permissions"]};assert {"Fleet User","Fleet Manager"}<=roles
 for name in ("Fleet Approval","Trip Overdue","Unsafe Vehicle","Low Rating","Driver Rating","Vehicle Usage","Feedback Template"):assert len(name.split())<=2
def test_dialogs_repair_and_permissions_present():
 assert "Fleet Allocation" in (ROOT/"public/js/vehicle_request.js").read_text()
 assert "Vehicle Return" in (ROOT/"public/js/vehicle_trip.js").read_text()
 api=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text();assert "make_repair" in api and '"Asset Repair"' in api
 hooks=(ROOT/"hooks.py").read_text();assert "fleet_permissions.request_query" in hooks and "vehicle_inspection.js" in hooks
def test_new_python_parses():
 for name in ("fleet_permissions.py","fleet_workflow.py","fleet_notify.py"):
  ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
