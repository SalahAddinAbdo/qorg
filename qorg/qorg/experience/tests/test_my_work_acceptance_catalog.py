from pathlib import Path
import ast
ROOT=Path(__file__).resolve().parents[1]

def test_staging_audit_is_read_only_and_gated():
    source=(ROOT/'my_work_acceptance.py').read_text()
    ast.parse(source)
    assert "'System Manager' not in frappe.get_roles" in source
    assert 'validate_company(company, frappe.session.user)' in source
    assert "'writes_performed':False" in source
    assert 'frappe.db.set_value' not in source
    assert 'frappe.db.sql(' not in source

def test_native_counter_and_provider_contracts_reused():
    source=(ROOT/'my_work_acceptance.py').read_text()
    assert 'reconcile_my_work(rows, switches or {})' in source
    assert 'build_my_work(company=company, user=frappe.session.user)' in source
    assert "build_page_presentation('my-work-center', company=company)" in source
    assert "'native_cards_retirement_allowed':False" in source
