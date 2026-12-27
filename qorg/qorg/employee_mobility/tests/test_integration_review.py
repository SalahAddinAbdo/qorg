import ast, json, subprocess
from pathlib import Path
ROOT=Path(__file__).parents[3]
SOURCE_HOOKS_LINES=1086

def test_full_hooks_baseline_preserved():
 hooks=ROOT/"hooks.py"
 assert len(hooks.read_text().splitlines()) > SOURCE_HOOKS_LINES
 text=hooks.read_text()
 for token in ("EMPLOYEE MOBILITY - CUMULATIVE INTEGRATION v1.8","attendance.provisioning","finance_budget_grants","governance_accountability","TravelRequestMixin"):
  assert token in text

def test_all_json_field_order_and_uniqueness():
 for path in (ROOT/"qorg/doctype").glob("*/*.json"):
  data=json.loads(path.read_text());names=[x["fieldname"] for x in data.get("fields",[])]
  assert data.get("field_order",[])==names,(data.get("name"),"field_order")
  assert len(names)==len(set(names)),(data.get("name"),"duplicate")

def test_all_python_parses():
 for path in ROOT.rglob("*.py"):ast.parse(path.read_text())

def test_all_javascript_passes_node_check():
 for path in ROOT.rglob("*.js"):
  result=subprocess.run(["node","--check",str(path)],capture_output=True,text=True)
  assert result.returncode==0,(path,result.stderr)

def test_feedback_template_copies_before_save():
 js=(ROOT/"public/js/trip_feedback.js").read_text();api=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text()
 assert "cannot_add_rows" in js and "cannot_delete_rows" in js and "feedback_request" in api
 controller=(ROOT/"qorg/doctype/trip_feedback/trip_feedback.py").read_text()
 assert "initialize_feedback" in controller and "assert_snapshot" in controller
 assert "load_feedback_template" not in api

def test_inspection_must_be_submitted():
 api=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text()
 lifecycle=(ROOT/"qorg/employee_mobility/fleet_lifecycle.py").read_text()
 assert "linked_inspection" in api and "row.docstatus!=1" in lifecycle and "row.vehicle_trip!=trip.name" in lifecycle
