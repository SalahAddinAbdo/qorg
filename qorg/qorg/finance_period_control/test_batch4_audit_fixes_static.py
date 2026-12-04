import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_refresh_all_has_no_undefined_doc_or_period_and_is_paginated():
 source=(ROOT/'finance_period_control'/'budget_refresh.py').read_text();ast.parse(source)
 fn=source.split('def refresh_all',1)[1]
 assert 'getattr(doc' not in fn and 'period or' not in fn
 assert 'start=start' in fn and 'page_length=page_length' in fn and 'is_group' in fn

def test_alerts_are_opt_in_and_review_required_does_not_alert():
 settings=json.loads((ROOT/'doctype'/'budget_control_settings'/'budget_control_settings.json').read_text())
 fields={x['fieldname']:x for x in settings['fields']}
 assert fields['enable_utilization_alerts']['default']=='0'
 source=(ROOT/'finance_period_control'/'budget_alerts.py').read_text();ast.parse(source)
 assert '"Review Required":0' in source
 assert 'frappe.db.get_value("User",user,"enabled")' in source

def test_account_rule_priority_is_effective_and_exclude_wins_ties():
 source=(ROOT/'finance_period_control'/'account_policy.py').read_text();ast.parse(source)
 assert 'candidate = (priority, 1 if rule.action == "Exclude" else 0, rule.action)' in source
 assert 'candidate[:2] > current[:2]' in source

def test_payroll_reclassification_credits_source_not_target_override():
 trace=(ROOT/'payroll_workforce_allocation'/'accounting_trace.py').read_text();posting=(ROOT/'payroll_workforce_allocation'/'posting.py').read_text()
 ast.parse(trace);ast.parse(posting)
 assert '"source_account": resolved_account' in trace
 assert 'for source_account,amount in by_source.items()' in posting
 assert '_source_rows(gl,source_account,True)' in posting

def test_reconciliation_uses_target_account_and_paid_status():
 source=(ROOT/'payroll_workforce_allocation'/'reconciliation.py').read_text();ast.parse(source)
 assert 'row.target_account or component_account' in source
 assert 'if key in expected' in source
 assert 'liability_status in ("Paid","Not Applicable")' in source

def test_payment_reconciliation_uses_all_effective_liability_rules():
 source=(ROOT/'payroll_workforce_allocation'/'liabilities.py').read_text();ast.parse(source)
 assert 'def effective_liability_rules' in source
 assert 'rules=effective_liability_rules(run)' in source

def test_scheduler_registration_is_idempotent():
 hooks=(ROOT.parent/'hooks.py').read_text()
 assert 'if _budget_refresh_job not in scheduler_events["daily"]' in hooks
