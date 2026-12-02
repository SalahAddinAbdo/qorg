import json,re
from pathlib import Path
ROOT=Path(__file__).parents[3]
SYSTEM={"name","docstatus","owner","creation","modified","modified_by","idx","parent","parentfield","parenttype"}
def test_report_sql_owned_fields_exist():
 schema={}
 for path in (ROOT/"qorg/doctype").glob("*/*.json"):
  d=json.loads(path.read_text());schema[d["name"]]={x["fieldname"] for x in d.get("fields",[])}|SYSTEM
 for path in (ROOT/"qorg/report").glob("*/*.py"):
  text=path.read_text();aliases={alias:doctype for doctype,alias in re.findall(r"(?:from|join)\s+`tab([^`]+)`\s+(\w+)",text,re.I)}
  for alias,doctype in aliases.items():
   if doctype not in schema:continue
   refs=set(re.findall(rf"\b{re.escape(alias)}\.([A-Za-z_][A-Za-z0-9_]*)",text));missing=refs-schema[doctype]
   assert not missing,(path,doctype,sorted(missing))
def test_workflow_doctypes_have_state_and_responsibility_fields():
 for folder in ("employee_time_permission","travel_report","vehicle_request","vehicle_trip","vehicle_inspection","trip_feedback"):
  d=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text());fields={x["fieldname"] for x in d["fields"]};assert "workflow_state" in fields and "custom_current_responsible_user" in fields,(folder,fields)
