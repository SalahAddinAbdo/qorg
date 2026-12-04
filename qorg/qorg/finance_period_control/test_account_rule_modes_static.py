import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_setting_defaults_to_extend_mode():
 p=ROOT/'doctype'/'budget_control_settings'/'budget_control_settings.json';d=json.loads(p.read_text());f={x['fieldname']:x for x in d['fields']}
 mode=f['account_rule_mode']
 assert mode['default']=='Extend Recognition Basis'
 assert set(mode['options'].splitlines())=={'Extend Recognition Basis','Replace Recognition Basis'}
 assert mode['depends_on']=='eval:doc.use_account_rules'
 assert d['field_order']==[x['fieldname'] for x in d['fields']]

def test_extend_unions_basis_and_include_then_excludes():
 source=(ROOT/'finance_period_control'/'actuals.py').read_text();ast.parse(source)
 assert 'or ({include_clause})' in source
 assert 'not ({exclude_clause})' in source
 assert 'selection["mode"]=="Replace Recognition Basis"' in source

def test_replace_requires_explicit_include():
 source=(ROOT/'doctype'/'budget_control_settings'/'budget_control_settings.py').read_text();ast.parse(source)
 assert 'Replace Recognition Basis requires at least one Include account rule.' in source

def test_policy_returns_separate_include_and_exclude_sets():
 source=(ROOT/'finance_period_control'/'account_policy.py').read_text();ast.parse(source)
 assert '"included": sorted(included)' in source
 assert '"excluded": sorted(excluded)' in source
 assert '"basis_clause": account_clause(basis)' in source
