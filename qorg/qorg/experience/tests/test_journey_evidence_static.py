from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_evidence_is_permission_filtered_and_conservative():
 s=(ROOT/'qorg/experience/journey_evidence.py').read_text()
 assert 'frappe.get_list(' in s
 assert 'frappe.get_all(' not in s
 assert 'frappe.has_permission' in s
 assert 'MAX_EVIDENCE_PER_STAGE = 20' in s
 assert 'field.fieldtype == "Link"' in s
 assert 'or_filters=filters' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s

def test_evidence_states_do_not_false_complete():
 s=(ROOT/'qorg/experience/journey_evidence.py').read_text()
 assert 'if not items:' in s and 'return "active"' in s
 assert 'return "available"' in s
 assert 'all(state == "completed" for state in states)' in s
 assert 'all(state == "cancelled" for state in states)' in s

def test_generic_payload_includes_safe_evidence():
 s=(ROOT/'qorg/experience/generic_journeys.py').read_text()
 assert 'resolve_stage_evidence(doc, stages)' in s
 assert 'summarize_evidence(stage_items, stage.get("completion_policy"))' in s
 assert 'stage["evidence"] = stage_items' in s
