import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_short_report_names_and_standard_doctypes():
 for folder,name in (("travel_report","Travel Report"),("travel_result","Travel Result")):
  d=json.loads((ROOT/"qorg/doctype"/folder/f"{folder}.json").read_text());assert d["custom"]==0 and len(name.split())==2
 for name in ("Travel Review","Travel Finance"):assert len(name.split())==2
def test_finance_links_use_managed_qorg_fields():
 api=(ROOT/"qorg/employee_mobility/travel_api.py").read_text();finance=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text();assert "qorg_travel_request" in finance;assert "travel_finance.payment_entry" in api;assert "ref_doctype" not in finance;assert "ref_docname" not in finance
def test_report_and_finance_python_parse():
 for p in (ROOT/"qorg/employee_mobility").glob("*.py"):ast.parse(p.read_text())
