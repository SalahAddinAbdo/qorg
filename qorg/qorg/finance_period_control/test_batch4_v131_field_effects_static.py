import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
def data(slug):return json.loads((ROOT/'doctype'/slug/f'{slug}.json').read_text())
def fields(slug):return {x['fieldname']:x for x in data(slug)['fields']}
def test_settings_dependencies_and_immediate_refresh():
 f=fields('budget_control_settings'); assert f['account_rules']['depends_on']=='eval:doc.use_account_rules'
 for n in ('alert_cooldown_hours','minimum_increase','recipient_roles','additional_recipients'):assert 'enable_utilization_alerts' in f[n]['depends_on']
 src=(ROOT/'doctype/budget_control_settings/budget_control_settings.py').read_text();ast.parse(src);assert 'def on_update' in src and 'budget_refresh.refresh_all' in src and 'Unknown recipient roles' in src
def test_generated_results_are_read_only():
 for slug in ('payroll_allocation_result','payroll_reconciliation_detail'):
  for f in data(slug)['fields']:
   if f['fieldtype'] not in ('Section Break','Column Break','Tab Break','HTML','Button'):assert f.get('read_only')==1
def test_policy_cascade_and_server_guards():
 js=(ROOT/'doctype/payroll_cost_policy/payroll_cost_policy.js').read_text(); py=(ROOT/'payroll_workforce_allocation/component_policy.py').read_text();ast.parse(py)
 for token in ('funding_treatment(frm','allocation_basis(frm','enable_dimension_split(frm','party_type(frm','name:["=",""]'):assert token in js
 for token in ('Funding Agreement must belong','Source Salary Component is required','Superseded Policy must start before'):assert token in py
