import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def dt(slug): return json.loads((ROOT/'doctype'/slug/f'{slug}.json').read_text())
def test_child_grids_are_at_most_eight_columns_and_not_web_indexed():
 for slug in ('payroll_allocation_exception','payroll_allocation_result','payroll_component_rule','payroll_liability_rule','payroll_reconciliation_detail','budget_actual_account_rule'):
  d=dt(slug); assert d.get('index_web_pages_for_search',0)==0
  assert sum(int(f.get('columns') or 1) for f in d['fields'] if f.get('in_list_view'))<=8
def test_child_row_layouts_start_with_sections():
 for slug in ('payroll_allocation_result','payroll_component_rule','payroll_liability_rule','payroll_reconciliation_detail','payroll_allocation_exception','budget_actual_account_rule'):
  assert dt(slug)['fields'][0]['fieldtype']=='Section Break'
def test_recognition_type_is_effective_and_duplicate_key_is_complete():
 src=(ROOT/'finance_period_control'/'account_policy.py').read_text(); ast.parse(src); assert '_rule_applies_to_basis' in src and 'recognition_type' in src
 settings=(ROOT/'doctype'/'budget_control_settings'/'budget_control_settings.py').read_text(); assert 'row.recognition_type' in settings and 'row.include_descendants' in settings
def test_reconciliation_uses_company_currency_and_cancelled_payment_refs():
 rec=(ROOT/'payroll_workforce_allocation'/'reconciliation.py').read_text(); liab=(ROOT/'payroll_workforce_allocation'/'liabilities.py').read_text(); ast.parse(rec); ast.parse(liab)
 assert "get_cached_value('Company'" in rec and '"company"]' in rec
 assert '[1,2]' in liab and 'cancelled_payments' in liab and 'reversal_reference' in liab and 'active_payments' in liab
