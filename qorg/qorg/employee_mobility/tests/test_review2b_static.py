import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_child_grids_max_eight_and_have_layouts():
 for folder in ("travel_fund","travel_result","vehicle_route","vehicle_passenger","inspection_item","feedback_item","trip_fuel","trip_incident","driver_class"):
  d=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text());assert len([x for x in d["fields"] if x.get("in_list_view")])<=8;assert any(x["fieldtype"]=="Section Break" for x in d["fields"])
def test_remaining_fleet_workflows_exist():
 text=(ROOT/"qorg/employee_mobility/fleet_workflow.py").read_text()
 for name in ("Vehicle Inspection Flow","Trip Feedback Flow","Supervisor Approval","Fleet Assignment","Post-trip Check","Action Required") : assert name in text
def test_vehicle_log_mapping_and_status_resolver():
 text=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text();assert '"fuel_qty":row.quantity' in text and '"price":row.unit_price' in text and "refresh_vehicle_status" in text
def test_filter_matrix_and_validators():
 matrix=json.loads((ROOT.parent/"FILTER_VALIDATION_MATRIX_v2.0.8.json").read_text());assert all(x.get("server_validator") for x in matrix)
 ast.parse((ROOT/"qorg/employee_mobility/link_filters.py").read_text())
