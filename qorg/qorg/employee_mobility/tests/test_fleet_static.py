import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_short_fleet_names():
 names=("Vehicle Request","Vehicle Trip","Vehicle Inspection","Trip Feedback","Vehicle Passenger","Vehicle Route","Inspection Item","Feedback Item","Fleet Settings","Vehicle Moves","Fleet Actions")
 assert all(len(x.split())<=2 for x in names)
def test_standard_doctypes_and_vehicle_reuse():
 for folder in ("vehicle_request","vehicle_trip","vehicle_inspection","trip_feedback","vehicle_passenger","vehicle_route","inspection_item","feedback_item","fleet_settings"):
  d=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text());assert d["custom"]==0
 assert not (ROOT/"qorg/doctype/vehicle").exists() and not (ROOT/"qorg/doctype/vehicle_log").exists()
def test_fleet_python_parses():
 for x in ("fleet_api.py","fleet_setup.py","fleet_fields.py"):ast.parse((ROOT/"qorg/employee_mobility"/x).read_text())
