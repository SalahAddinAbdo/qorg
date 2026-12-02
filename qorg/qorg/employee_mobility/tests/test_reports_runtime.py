import ast
from pathlib import Path
import frappe
from frappe.tests import IntegrationTestCase
ROOT=Path(__file__).parents[3]
REPORTS=("driver_rating","fleet_actions","time_balance","time_review","time_actions","travel_finance","travel_review","travel_settlement","travel_follow_up","vehicle_moves","vehicle_usage")
class TestMobilityReports(IntegrationTestCase):
 def test_no_report_uses_values_before_assignment(self):
  for folder in REPORTS:
   tree=ast.parse((ROOT/"qorg/report"/folder/f"{folder}.py").read_text());fn=next(x for x in tree.body if isinstance(x,ast.FunctionDef) and x.name=="execute");assigned=set()
   for stmt in fn.body:
    loads={n.id for n in ast.walk(stmt) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Load)};self.assertFalse(({"v","values","c","conditions","params"}&loads)-assigned,(folder,loads,assigned));assigned|={n.id for n in ast.walk(stmt) if isinstance(n,ast.Name) and isinstance(n.ctx,ast.Store)}
 def test_every_report_execute_returns_valid_contract(self):
  frappe.set_user("Administrator")
  company=frappe.db.get_value("Company",{},"name")
  for folder in REPORTS:
   execute=frappe.get_attr(f"qorg.qorg.report.{folder}.{folder}.execute")
   filters={"from_date":"2026-01-01","to_date":"2026-12-31","as_on":"2026-12-31","view":"Full"}
   if company:filters["company"]=[company]
   result=execute(filters);self.assertIsInstance(result,tuple,folder);self.assertEqual(len(result),5,folder);columns,data,message,chart,summary=result;self.assertIsInstance(columns,list,folder);self.assertIsInstance(data,list,folder);self.assertTrue(chart is None or isinstance(chart,dict),folder);self.assertTrue(summary is None or isinstance(summary,list),folder)
