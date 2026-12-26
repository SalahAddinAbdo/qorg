import ast
from pathlib import Path
ROOT=Path(__file__).parents[3]
def test_standard_finance_services_are_reused():
 text=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text()
 assert "get_payment_entry_for_employee" in text
 assert "get_expense_claim_advances" in text
 assert '"Expense Claim Advance"' not in text
def test_currency_grouping_and_settlement_formula():
 text=(ROOT/"qorg/employee_mobility/travel_finance.py").read_text()
 for token in ("advance_options","claim_options","base_grand_total","direct","payable","recoverable"):
  assert token in text
 assert "row.get(payable_field))*rate-flt(row.base_total_amount_reimbursed)" in text
 assert "flt(row.paid_amount)-flt(row.claimed_amount)-flt(row.return_amount)" in text
def test_finance_mixins_and_payment_fields():
 hooks=(ROOT/"hooks.py").read_text();fields=(ROOT/"qorg/employee_mobility/travel_fields.py").read_text()
 assert "EmployeeAdvanceTravelMixin" in hooks and "ExpenseClaimTravelMixin" in hooks
 assert '"Payment Entry": [' in fields and "qorg_payment_purpose" in fields
def test_finance_python_parses():
 for name in ("travel_finance.py","finance_mixins.py","travel_api.py"):
  ast.parse((ROOT/"qorg/employee_mobility"/name).read_text())
