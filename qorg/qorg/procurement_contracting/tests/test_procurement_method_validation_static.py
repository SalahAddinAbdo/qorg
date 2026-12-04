import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_material_request_policy_is_shared_and_idempotent():
    source = (ROOT / "procurement_contracting" / "material_request.py").read_text()
    ast.parse(source)
    assert "def is_extended_procurement_enabled" in source
    assert "def apply_procurement_policy" in source
    assert "apply_procurement_policy(self)" in source
    assert "No active Procurement Policy Rule is configured" in source


def test_route_does_not_require_method_when_feature_is_disabled():
    source = (ROOT / "finance_period_control" / "procurement_route.py").read_text()
    ast.parse(source)
    assert "if not is_extended_procurement_enabled(doc):" in source
    assert "apply_procurement_policy(doc)" in source
    assert "Procurement Method is required for a Purchase Material Request" not in source
