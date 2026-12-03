import ast
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_provisioning_dependency_order_is_explicit_and_safe():
    text = (ROOT / "provisioning.py").read_text(encoding="utf-8")
    required_order = (
        'result["travel_fields"]',
        'result["fleet_fields"]',
        'result["workflow_fields"]',
        'result["time_workflow"]',
        'result["travel_workflows"]',
        'result["fleet_workflows"]',
        'result["templates"]',
        'result["time_notifications"]',
        'result["fleet_notifications"]',
        'result["indexes"]',
        'result["print"]',
    )
    positions = [text.index(token) for token in required_order]
    assert positions == sorted(positions)
    ast.parse(text)


def test_workflow_fields_are_created_idempotently_before_notifications():
    text = (ROOT / "workflow_fields.py").read_text(encoding="utf-8")
    for doctype in (
        "Employee Time Permission", "Travel Request", "Travel Report",
        "Vehicle Request", "Vehicle Trip", "Vehicle Inspection", "Trip Feedback",
    ):
        assert f'"{doctype}"' in text
    assert 'meta.get_field("workflow_state")' in text
    assert "create_custom_fields" in text
    assert "in_standard_filter" in text
    assert "allow_on_submit" in text
    ast.parse(text)
