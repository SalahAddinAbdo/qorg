from pathlib import Path
SRC = (Path(__file__).resolve().parents[1] / 'journey_domain_adapters.py').read_text()

def test_child_rows_do_not_use_get_list():
    assert 'frappe.get_list(\n        child_doctype' not in SRC
    assert 'frappe.get_list(\n        "Payment Entry Reference"' not in SRC
    assert 'frappe.get_all(\n        child_doctype' in SRC
    assert 'frappe.get_all(\n        "Payment Entry Reference"' in SRC

def test_parent_read_permission_is_checked_before_returning_names():
    assert '_readable(parent_doctype, name)' in SRC
    assert '_readable("Payment Entry", name)' in SRC
    assert 'limit_page_length=LIMIT * 5' in SRC
