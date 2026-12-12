import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1] / "qorg/experience"


def test_responsibility_provider_is_bounded_and_permission_checked():
    source = (ROOT / "attention_providers.py").read_text()
    assert 'key="current_responsibility"' in source
    assert 'frappe.get_list(' in source
    assert 'frappe.has_permission(doctype, "read", doc=row.name)' in source
    assert 'document_company_keys(' in source
    assert 'RESPONSIBILITY_DOCTYPES' in source
    ast.parse(source)


def test_dedup_preserves_provenance():
    source = (ROOT / "attention.py").read_text()
    assert 'source_providers' in source
    assert 'item["provider"] in ("workflow", "todo")' in source
    ast.parse(source)


def test_my_work_reuses_existing_registry():
    source = (ROOT / "my_work.py").read_text()
    assert 'collect_attention(' in source
    assert 'user != frappe.session.user' in source
    ast.parse(source)
