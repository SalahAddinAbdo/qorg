import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_cost_distribution_integration():
 text=(ROOT/"qorg/employee_mobility/cost_distribution.py").read_text();finance=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text()
 assert "custom_cost_distributions" in text and "Cost Distribution Row" not in text
 assert "sync_claim(claim,request)" in finance
def test_direct_vendor_payment_not_employee_recoverable_by_default():
 fields=(ROOT/"qorg/doctype/travel_fund/travel_fund.json").read_text();finance=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text()
 assert "employee_settlement_relevant" in fields and "employee_costs" in finance
 assert "employee_settlement_relevant" not in finance.split("def settlement_values",1)[1].split("def settlement(",1)[0]
def test_all_sql_reports_company_aware():
 for name in ("time_balance","time_review","time_actions","travel_review","travel_finance","travel_follow_up","vehicle_moves","vehicle_usage","driver_rating","fleet_actions"):
  path=ROOT/"qorg/report"/name/(name+".py");text=path.read_text()
  assert "company_condition" in text and ("parent_condition" in text or any(dt in text for dt in ("Employee Time Permission","Time Permission Ledger","Travel Request","Travel Report","Vehicle Trip"))),path
 assert "travel_finance" in (ROOT/"qorg/report/travel_settlement/travel_settlement.py").read_text()
def test_review2_modules_parse():
 for name in ("cost_distribution.py","message_templates.py","migration.py","report_utils.py"):ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
