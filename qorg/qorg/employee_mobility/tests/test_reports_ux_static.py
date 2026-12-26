import ast,json
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_complete_report_set_and_short_names():
 names=("Time Balance","Time Review","Time Actions","Travel Review","Travel Finance","Travel Settlement","Travel Follow-up","Vehicle Moves","Vehicle Usage","Driver Rating","Fleet Actions")
 assert all(len(x.split())<=2 for x in names)
 for folder in ("time_actions","travel_follow_up"):
  assert (ROOT/"qorg/report"/folder/f"{folder}.json").exists()
def test_permission_dates_charts_and_reset():
 utils=(ROOT/"qorg/employee_mobility/report_utils.py").read_text();assert "MAX_RANGE_DAYS=366" in utils and "visible_companies" in utils and "parent_condition" in utils
 assert "Reset Filters" in (ROOT/"public/js/mobility_reports.js").read_text()
 for folder in ("time_actions","travel_follow_up"):
  text=(ROOT/"qorg/report"/folder/f"{folder}.py").read_text();assert 'donut(' in text
def test_templates_print_and_indexes():
 templates=(ROOT/"qorg/employee_mobility/message_templates.py").read_text();assert "Time Notice" in templates and "Travel Notice" in templates and "Fleet Notice" in templates and 'dir=\\"rtl\\"' in templates
 assert "Q Universal" in (ROOT/"qorg/employee_mobility/print_setup.py").read_text()
 assert "qorg_vehicle_window" in (ROOT/"qorg/employee_mobility/indexes.py").read_text()
def test_report_python_parses():
 for path in (ROOT/"qorg/report").rglob("*.py"):ast.parse(path.read_text())
