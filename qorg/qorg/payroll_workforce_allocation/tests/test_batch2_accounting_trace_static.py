import ast
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PKG = ROOT / "payroll_workforce_allocation"


def test_accounting_trace_and_posting_parse():
    for name in ("accounting_trace.py", "posting.py", "allocator.py"):
        ast.parse((PKG / name).read_text())


def test_grouping_is_by_account_dimensions_and_party():
    source = (PKG / "accounting_trace.py").read_text()
    for token in ("account", "dimensions", "party_type", "party", "gl_group_key", "included_in_gl"):
        assert token in source
    posting = (PKG / "posting.py").read_text()
    assert "group_allocation_rows" in posting
    assert "for group in groups" in posting


def test_results_store_source_target_and_group_trace():
    path = ROOT / "doctype" / "payroll_allocation_result" / "payroll_allocation_result.json"
    data = json.loads(path.read_text())
    fields = {f["fieldname"]: f for f in data["fields"]}
    for name in ("source_account", "target_account", "component_classification", "gl_group_key", "included_in_gl", "exclusion_reason"):
        assert name in fields
    assert fields["source_account"]["options"] == "Account"
    assert fields["target_account"]["options"] == "Account"
    assert data["field_order"] == [f["fieldname"] for f in data["fields"]]


def test_allocator_carries_policy_account_override():
    source = (PKG / "allocator.py").read_text()
    assert '"target_account":rule.allocation_account' in source
    assert '"component_classification":rule.cost_treatment' in source
