import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def dt(slug):return json.loads((ROOT/'doctype'/slug/f'{slug}.json').read_text())
def test_settings_and_account_rules_exist():
 settings=dt('budget_control_settings');f={x['fieldname']:x for x in settings['fields']}
 for name in ('warning_threshold','critical_threshold','include_open_commitments','alert_cooldown_hours','minimum_increase','account_rules'):assert name in f
 assert f['account_rules']['options']=='Budget Actual Account Rule'
 rules=dt('budget_actual_account_rule');rf={x['fieldname']:x for x in rules['fields']}
 for name in ('company','account','include_descendants','action','recognition_type','effective_from','effective_to','priority'):assert name in rf

def test_budget_line_has_critical_and_alert_trace():
 d=dt('budget_line');f={x['fieldname']:x for x in d['fields']}
 assert 'Critical' in f['projection_status']['options']
 for name in ('last_alerted_status','last_alerted_on','last_alerted_utilization'):assert name in f

def test_account_policy_and_alerts_parse_and_cover_required_paths():
 for name in ('account_policy.py','budget_alerts.py','budget_refresh.py','actuals.py','projection.py'):
  source=(ROOT/'finance_period_control'/name).read_text();ast.parse(source)
 source=(ROOT/'finance_period_control'/'account_policy.py').read_text()
 for token in ('lft','rgt','Exclude','effective_from','effective_to'):assert token in source
 alerts=(ROOT/'finance_period_control'/'budget_alerts.py').read_text()
 for token in ('Warning','Critical','Over Budget','alert_cooldown_hours','minimum_increase','Notification Log','Budget Alert Log'):assert token in alerts

def test_gl_hooks_and_daily_safety_refresh():
 hooks=(ROOT.parent/'hooks.py').read_text()
 assert '_qorg_add_doc_event("GL Entry", "after_insert"' in hooks
 assert '_qorg_add_doc_event("GL Entry", "on_trash"' in hooks
 assert 'budget_refresh.refresh_all' in hooks
