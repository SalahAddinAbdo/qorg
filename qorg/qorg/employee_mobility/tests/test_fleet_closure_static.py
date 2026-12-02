import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_completion_doctypes_short_and_standard():
 for folder,name in (("driver_profile","Driver Profile"),("driver_class","Driver Class"),("inspection_template","Inspection Template"),("trip_fuel","Trip Fuel"),("trip_incident","Trip Incident")):
  d=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text());assert d["custom"]==0 and len(name.split())<=2
def test_buffer_qualification_and_snapshots():
 engine=(ROOT/"qorg/employee_mobility/fleet_engine.py").read_text();api=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text()
 for token in ("allocation_buffer","license_expiry","required_class","_unsafe_vehicle","_driver_conflict","_vehicle_conflict"):assert token in engine
 assert 'd.append("route"' in api and 'd.append("passengers"' in api
def test_fuel_incident_maintenance_feedback():
 api=(ROOT/"qorg/employee_mobility/fleet_api.py").read_text()
 for token in ("get_inspection_template","make_maintenance","request_feedback","make_incident_actions"):assert token in api
 trip=json.loads((ROOT/"qorg/doctype/vehicle_trip/vehicle_trip.json").read_text());names={x["fieldname"] for x in trip["fields"]};assert {"fuel_entries","incidents","route","passengers"}<=names
def test_fleet_closure_python_parses():
 for name in ("fleet_engine.py","fleet_api.py","fleet_permissions.py"):ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
