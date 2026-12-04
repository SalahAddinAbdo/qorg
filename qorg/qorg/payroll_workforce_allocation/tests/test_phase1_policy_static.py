import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def doctype(slug):
    return json.loads((ROOT / "doctype" / slug / f"{slug}.json").read_text())


def fields(slug):
    return {f["fieldname"]: f for f in doctype(slug)["fields"]}


def test_component_rule_has_complete_classification_and_accounting_controls():
    fs = fields("payroll_component_rule")
    options = set(fs["cost_treatment"]["options"].splitlines())
    assert {"Allocable Earning", "Non-allocable Earning", "Employer Contribution", "Employee Deduction", "Statutory Liability", "Balance Sheet Deduction", "Informational", "Excluded"} <= options
    for name in ("include_in_employee_cost", "allocation_account", "default_party_type", "default_party"):
        assert name in fs
    assert fs["default_party"]["options"] == "default_party_type"


def test_liability_rule_supports_party_and_partial_settlement():
    fs = fields("payroll_liability_rule")
    for name in ("party_type", "party", "allow_partial_payment", "payment_account"):
        assert name in fs
    assert fs["party"]["options"] == "party_type"


def test_results_and_exceptions_are_traceable():
    result = fields("payroll_allocation_result")
    for name in ("component_classification", "gl_group_key", "included_in_gl", "exclusion_reason"):
        assert name in result
    exception = fields("payroll_allocation_exception")
    assert exception["exception_code"]["reqd"] == 1
    assert "MISSING_ACCRUAL_ENTRY" in exception["exception_code"]["options"]
    assert "PAYMENT_MISMATCH" in exception["exception_code"]["options"]


def test_field_order_matches_fields():
    for slug in ("payroll_component_rule", "payroll_liability_rule", "payroll_allocation_result", "payroll_allocation_exception"):
        data = doctype(slug)
        assert data["field_order"] == [f["fieldname"] for f in data["fields"]]
