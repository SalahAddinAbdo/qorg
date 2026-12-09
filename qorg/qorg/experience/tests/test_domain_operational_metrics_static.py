from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_operational_rules_cover_requested_domains():
 s=(ROOT/'qorg/experience/domain_operational_metrics.py').read_text()
 for doctype in ('Asset Custody','Asset Incident','Vehicle Request','Vehicle Trip','Vehicle Inspection','Trip Feedback','Travel Fund','Travel Report','Training Need Request','Training Assessment','Training Follow-up','Evaluation Assignment','Participation Evaluation','Service Allowance Accrual','Service and Allowance Accrual'):
  assert f'"{doctype}"' in s
 assert 'is_overdue' in s and 'expected_return_date' in s and 'due_date' in s
 assert 'frappe.has_permission' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s
def test_journey_metrics_merges_operational_state():
 s=(ROOT/'qorg/experience/journey_metrics.py').read_text()
 assert 'get_operational_metrics' in s and 'operational_state' in s
 assert 'if operational:' in s
