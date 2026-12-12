from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_domain_adapters_cover_buying_selling_payment_and_fleet_children():
 s=(ROOT/'qorg/experience/journey_domain_adapters.py').read_text()
 for value in ('Purchase Order Item','Purchase Receipt Item','Purchase Invoice Item','Sales Order Item','Delivery Note Item','Sales Invoice Item','Payment Entry Reference','Trip Fuel'):
  assert f'"{value}"' in s
 assert 'reference_doctype' in s and 'reference_name' in s
 assert 'against_sales_order' in s and 'delivery_note' in s and 'purchase_receipt' in s

def test_adapters_apply_permissions_limits_and_no_writes():
 s=(ROOT/'qorg/experience/journey_domain_adapters.py').read_text()
 assert 'LIMIT = 20' in s
 assert 'frappe.get_all(' in s and '_readable(parent_doctype, name)' in s
 assert 'frappe.get_list(\n        child_doctype' not in s
 assert 'frappe.has_permission' in s
 assert '.save(' not in s and 'db.set_value' not in s and '.insert(' not in s
 assert 'distinct=True' in s

def test_generic_journey_merges_domain_evidence():
 s=(ROOT/'qorg/experience/generic_journeys.py').read_text()
 assert 'resolve_domain_evidence(key, doc, stages)' in s
 assert 'direct_evidence.setdefault(stage_key, []).extend(items)' in s
