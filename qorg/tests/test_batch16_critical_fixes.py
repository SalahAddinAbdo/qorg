import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_assignment_identity_and_confidentiality():
    provider=(ROOT/'qorg/experience/attention_providers.py').read_text()
    attention=(ROOT/'qorg/experience/attention.py').read_text()
    js=(ROOT/'qorg/page/my_work_center/my_work_center.js').read_text()
    assert 'assignee_field = next(' in provider
    assert 'if not assignee_field:' in provider
    assert 'if not frappe.has_permission(row.reference_type, "read", doc=row.reference_name):' in provider
    assert 'context.get("company") and (not reference' in provider
    assert '"action_id":' in attention
    assert 'const identity = i.action_id' in js
    ast.parse(provider)

def test_company_boundary_and_public_widget_payload():
    boundary=(ROOT/'qorg/experience/page_access.py').read_text()
    registry=(ROOT/'qorg/experience/widget_registry.py').read_text()
    assert 'frappe.has_permission("Company", "read", doc=company)' in boundary
    assert 'if key != "provider"' in registry
    for module in ('my_work','executive_brief','profile_governance'):
        text=(ROOT/f'qorg/experience/{module}.py').read_text()
        assert 'validate_company(' in text
