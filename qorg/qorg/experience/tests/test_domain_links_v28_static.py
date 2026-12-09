from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_journeys_include_actual_child_and_follow_up_stages():
 s=(ROOT/'qorg/experience/generic_journeys.py').read_text()
 for value in ('"Trip Incident"','"Training Result"','"Development Action"','"Asset Incident"','"Asset Repair"'):
  assert value in s

def test_fleet_incident_child_table_adapter_is_explicit():
 s=(ROOT/'qorg/experience/journey_domain_adapters.py').read_text()
 assert '("Vehicle Trip", "Trip Incident", "incidents")' in s
 assert '("Vehicle Trip", "Trip Fuel", "fuel_entries")' in s

def test_travel_and_accrual_metrics_use_actual_metadata_fields():
 s=(ROOT/'qorg/experience/domain_operational_metrics.py').read_text()
 for value in ('settlement_status','approved_amount','advance_amount','claimed_amount','payable_amount','recoverable_amount','operational_status','total_net_payable','journal_entry'):
  assert f'"{value}"' in s
 assert '"partially paid", "pending"' in s
 assert '"recoverable", "reversed"' in s
