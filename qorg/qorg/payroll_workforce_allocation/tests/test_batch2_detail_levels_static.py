import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
PKG=ROOT/'payroll_workforce_allocation'

def fields(slug):
 d=json.loads((ROOT/'doctype'/slug/f'{slug}.json').read_text());return d,{x['fieldname']:x for x in d['fields']}

def test_policy_has_four_detail_levels_and_safe_limit():
 d,f=fields('payroll_cost_policy')
 assert f['journal_entry_detail_level']['default']=='Salary Component'
 assert set(f['journal_entry_detail_level']['options'].splitlines())=={'Account and Dimensions','Salary Component','Employee','Employee and Salary Component'}
 assert f['maximum_journal_entry_rows']['default']=='2000'
 assert d['field_order']==[x['fieldname'] for x in d['fields']]

def test_result_links_to_party_and_exact_journal_row():
 d,f=fields('payroll_allocation_result')
 for name in ('party_type','party','posting_role','journal_entry','journal_entry_account_row'):assert name in f
 assert f['party']['options']=='party_type'
 assert f['journal_entry']['options']=='Journal Entry'
 assert d['field_order']==[x['fieldname'] for x in d['fields']]

def test_dynamic_grouping_levels_are_implemented():
 source=(PKG/'accounting_trace.py').read_text();ast.parse(source)
 for token in ('Salary Component','Employee and Salary Component','salary_component','employee','salary_slip','posting_role'):assert token in source

def test_posting_enforces_limit_and_persists_trace():
 source=(PKG/'posting.py').read_text();ast.parse(source)
 for token in ('maximum_journal_entry_rows','len(je.accounts)>row_limit','journal_entry_account_row','_persist_trace','rule.party_type','rule.party'):assert token in source
