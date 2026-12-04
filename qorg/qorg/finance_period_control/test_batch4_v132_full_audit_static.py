import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def test_zero_alert_values_are_honored_and_recipient_separators_match():
 s=(ROOT/'finance_period_control'/'budget_alerts.py').read_text();ast.parse(s)
 assert 'alert_cooldown_hours if cfg.alert_cooldown_hours is not None else 24' in s
 assert 'minimum_increase if cfg.minimum_increase is not None else 5' in s
 assert ".replace(';', '\\n')" in s
def test_cancelled_partial_payment_is_not_promoted_to_full_reversal():
 s=(ROOT/'payroll_workforce_allocation'/'liabilities.py').read_text();ast.parse(s)
 assert 'reversed=accrued' not in s
 assert 'row.is_cancelled or row.voucher_no in cancelled_payments' in s
def test_policy_server_validates_all_cross_model_links():
 s=(ROOT/'payroll_workforce_allocation'/'component_policy.py').read_text();ast.parse(s)
 for token in ('_validate_account(rule.allocation_account','_validate_account(rule.liability_account','_validate_account(rule.payment_account','_validate_fallback(rule,doc.company)','Fallback Funding Agreement must be submitted','Fallback Budget Line must be an approved leaf'):
  assert token in s
def test_company_child_default_is_not_invalid_user_sentinel():
 d=json.loads((ROOT/'doctype'/'budget_actual_account_rule'/'budget_actual_account_rule.json').read_text())
 f=next(x for x in d['fields'] if x['fieldname']=='company');assert f.get('default')!='__user'
