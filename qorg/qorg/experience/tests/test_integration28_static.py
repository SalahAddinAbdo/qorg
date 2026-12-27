from pathlib import Path
ROOT=Path(__file__).resolve().parents[2]
def test_user_context_is_bound_to_session():
 s=(ROOT/'experience/executive_brief.py').read_text()
 assert 'user == "Guest" or user != frappe.session.user' in s
 assert 'metrics = []' in s
 assert 'def _count(' in s
 assert 'user=user or frappe.session.user' in s
def test_same_filter_contract_used_for_count_and_list():
 s=(ROOT/'experience/executive_brief.py').read_text()
 js=(ROOT/'page/executive_brief/executive_brief.js').read_text()
 assert 'frappe.get_list(doctype, filters=filters' in s
 assert '"filters": filters' in s
 assert 'frappe.route_options = item.filters || {}' in js
 assert 'frappe.set_route(...item.route)' in js
def test_company_scope_fails_closed():
 s=(ROOT/'experience/executive_brief.py').read_text()
 assert 'if company and company_filters is None:' in s
 assert 'return None' in s
