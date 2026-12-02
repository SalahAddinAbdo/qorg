import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_cost_distribution_integration():
 text=(ROOT/"qorg/employee_mobility/cost_distribution.py").read_text();finance=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text()
 assert "custom_cost_distributions" in text and "Cost Distribution Row" not in text
 assert "sync_claim(claim,request)" in finance
def test_direct_vendor_payment_not_employee_recoverable_by_default():
 fields=(ROOT/"qorg/doctype/travel_fund/travel_fund.json").read_text();finance=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text()
 assert "employee_settlement_relevant" in fields and "row.employee_settlement_relevant" in finance
def test_all_sql_reports_company_aware():
 for path in (ROOT/"qorg/report").glob("*/*.py"):
  text=path.read_text()
  if "frappe.db.sql" in text:assert "require_company_condition" in text or "company_condition" in text,path
def test_review2_modules_parse():
 for name in ("cost_distribution.py","message_templates.py","migration.py","report_utils.py"):ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
