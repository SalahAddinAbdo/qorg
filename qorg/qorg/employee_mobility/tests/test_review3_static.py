import json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_all_reports_have_multiselect_views_charts_and_summary():
 for path in (ROOT/"qorg/report").glob("*/*.js"):
  text=path.read_text();assert "MultiSelectList" in text,path;assert 'fieldname:"view"' in text,path
 for path in (ROOT/"qorg/report").glob("*/*.py"):
  text=path.read_text();assert '"type"' in text or "from qorg.qorg.report.travel_finance" in text,path;assert "summary(" in text or "from qorg.qorg.report.travel_finance" in text,path
def test_all_child_tables_are_structured_and_grid_limited():
 for path in (ROOT/"qorg/doctype").glob("*/*.json"):
  data=json.loads(path.read_text())
  if data.get("istable"):
   assert any(x["fieldtype"]=="Section Break" for x in data["fields"]),path
   assert len([x for x in data["fields"] if x.get("in_list_view")])<=8,path
def test_email_template_branded_bilingual_and_central():
 text=(ROOT/"qorg/employee_mobility/message_templates.py").read_text();assert "company_logo" in text and "custom_print_primary_color" in text and "custom_print_accent_color" in text and 'dir=\\"rtl\\"' in text 
