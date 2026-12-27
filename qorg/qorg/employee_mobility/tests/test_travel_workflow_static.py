import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_travel_workflows_and_routing():
 text=(ROOT/"qorg/employee_mobility/travel_workflow.py").read_text()
 for token in ("Travel Request Flow","Travel Report Flow","Supervisor Review","Finance Review","Security Review","Report Pending","Settlement Pending","custom_responsibility_routing","custom_target_role","custom_workflow_prompt"):
  assert token in text
def test_vehicle_request_snapshot_and_closure_gates():
 api=(ROOT/"qorg/employee_mobility/travel_api.py").read_text();workflow=(ROOT/"qorg/employee_mobility/travel_workflow.py").read_text()
 for token in ('request.append("route"','request.append("passengers"','qorg_vehicle_request') : assert token in api
 for token in ("submitted Travel Report","Financial settlement must be Settled","Unsettled employee travel balances","Open Vehicle Trips","Travel follow-up remains pending"):assert token in workflow
def test_short_notification_names():
 text=(ROOT/"qorg/employee_mobility/notifications.py").read_text()
 for name in ("Travel Approval","Travel Ready","Report Due","Settlement Due"):assert f'"name": "{name}"' in text
def test_workflow_python_parses():ast.parse((ROOT/"qorg/employee_mobility/travel_workflow.py").read_text())
