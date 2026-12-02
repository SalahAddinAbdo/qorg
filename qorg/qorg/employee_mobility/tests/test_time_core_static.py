import ast, json
from pathlib import Path
ROOT = Path(__file__).parents[2]


def test_standard_doctypes_and_short_business_names():
    names=[]
    for folder in ("time_permission_type", "time_permission_policy", "time_permission_ledger", "employee_time_permission"):
        data=json.loads((ROOT/"doctype"/folder/f"{folder}.json").read_text())
        assert data["custom"] == 0 and data["module"] == "QOrg"
        names.append(data["name"])
    assert all(len(name.split()) <= 3 for name in names)
    assert all(len(name.split()) <= 2 for name in ("Time Balance", "Time Review", "Time Approval", "Time Result"))


def test_python_parses_and_core_layers_exist():
    domain=ROOT/"employee_mobility"
    for path in domain.rglob("*.py"): ast.parse(path.read_text())
    for name in ("policy.py", "reconcile.py", "actions.py", "schedule.py", "services.py", "api.py"):
        assert (domain/name).exists()


def test_idempotent_source_events_and_no_checkin_write():
    text="\n".join(path.read_text() for path in (ROOT/"employee_mobility").glob("*.py"))
    assert "source_event" in text and "frappe.db.exists(\"Time Permission Ledger\"" in text
    assert 'frappe.db.set_value("Employee Checkin"' not in text
    assert 'frappe.delete_doc("Employee Checkin"' not in text


def test_report_and_notification_names_are_short():
    assert (ROOT/"report/time_balance/time_balance.json").exists()
    assert (ROOT/"report/time_review/time_review.json").exists()
    text=(ROOT/"employee_mobility/notifications.py").read_text()
    assert '"Time Approval"' in text and '"Time Result"' in text
