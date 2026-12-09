from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]
def test_catalog_covers_shipped_operating_domains_and_correct_names():
 s=(ROOT/'qorg/experience/generic_journeys.py').read_text()
 for key in ('fleet_lifecycle','training_lifecycle','performance_evaluation','travel_and_settlement','service_allowance_accrual'):
  assert f'"{key}"' in s
 assert '"Procure Acceptance"' in s and '"Purchase Acceptance"' not in s
 assert '"Asset Custody"' in s and '"Asset Custody Transfer"' not in s
 for doctype in ('Vehicle Request','Vehicle Inspection','Vehicle Trip','Training Need Request','Training Assessment','Training Follow-up','Evaluation Assignment','Travel Fund','Travel Report','Service and Allowance Accrual'):
  assert f'"{doctype}"' in s
def test_catalog_runtime_audit_is_read_only_and_restricted():
 s=(ROOT/'qorg/experience/domain_process_catalog.py').read_text()
 assert 'frappe.only_for("System Manager")' in s and 'missing_doctypes' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s
