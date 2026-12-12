from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_metrics_cover_partial_amounts_and_returns():
 s=(ROOT/'qorg/experience/journey_metrics.py').read_text()
 for field in ('per_received','per_billed','per_delivered','outstanding_amount','total_allocated_amount','unallocated_amount','is_return','return_against'):
  assert f'"{field}"' in s
 assert 'return "partial"' in s and 'return "returned"' in s
 assert 'frappe.has_permission' in s
 assert '.save(' not in s and 'db.set_value' not in s

def test_evidence_merges_metric_state_and_payload():
 e=(ROOT/'qorg/experience/journey_evidence.py').read_text()
 d=(ROOT/'qorg/experience/journey_domain_adapters.py').read_text()
 j=(ROOT/'public/js/journey_experience.js').read_text()
 assert 'completion_from_metrics' in e and '"metrics": metrics' in e
 assert 'completion_from_metrics' in d and '"metrics": metrics' in d
 assert 'partial: __("Partial")' in j and 'returned: __("Returned")' in j if 'partial: __("Partial")' in j else 'labels[stage.state]' in j and 'stage.state_reason' in j
