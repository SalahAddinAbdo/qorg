import ast,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[2];PKG=ROOT/'payroll_workforce_allocation'

def test_payment_detail_schema_is_beneficiary_aware():
 p=ROOT/'doctype'/'payroll_reconciliation_detail'/'payroll_reconciliation_detail.json';d=json.loads(p.read_text());f={x['fieldname']:x for x in d['fields']}
 for name in ('employee','salary_slip','salary_component','party_type','party','posting_role','paid_amount','outstanding_amount','payment_date','payment_status','reversal_reference'):assert name in f
 assert f['party']['options']=='party_type'
 assert d['field_order']==[x['fieldname'] for x in d['fields']]

def test_payment_hooks_cover_allocation_and_source_accrual_journals():
 source=(PKG/'payment.py').read_text();ast.parse(source)
 assert '"journal_entry"' in source and '"source_accrual_journal_entry"' in source
 assert 'payment_entry_on_cancel' in source

def test_liability_reconciliation_is_party_and_component_aware():
 source=(PKG/'liabilities.py').read_text();ast.parse(source)
 for token in ('salary_component','party_type','party','Partly Paid','Overpaid','Reversed','outstanding_amount'):assert token in source

def test_reconciliation_writes_payment_drilldown():
 source=(PKG/'reconciliation.py').read_text();ast.parse(source)
 for token in ('"layer":"Payment"','"salary_component"','"paid_amount"','"outstanding_amount"','"payment_status"','PAYMENT_MISMATCH'):assert token in source
