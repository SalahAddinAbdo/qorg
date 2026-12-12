import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_recent_activity_permissions_and_scope():
    text=(ROOT/'qorg/experience/recent_activity.py').read_text()
    assert 'user != frappe.session.user' in text
    assert 'frappe.get_list("ToDo"' in text
    assert 'document_company_keys(' in text
    assert 'frappe.has_permission(row.reference_type, "read", doc=row.reference_name)' in text
    ast.parse(text)

def test_sections_use_actual_data_and_settings():
    work=(ROOT/'qorg/experience/my_work.py').read_text()
    executive=(ROOT/'qorg/experience/executive_brief.py').read_text()
    assert 'my_work_show_recent' in work
    assert 'get_recent_activity(user=user, company=company)' in work
    assert 'executive_show_analytics' in executive
    assert 'for metric in metrics' in executive
