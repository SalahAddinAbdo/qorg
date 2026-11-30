from pathlib import Path
ROOT = Path(__file__).parents[3]
API = Path(__file__).parents[1] / "employee_insights.py"
JS = ROOT / "public" / "js" / "employee_project_insights.js"
HOOKS = ROOT / "hooks.py"


def test_employee_api_is_permission_gated_and_uses_qorg_assignment():
    text = API.read_text(encoding="utf-8")
    assert 'frappe.has_permission("Employee", "read", employee)' in text
    assert '"custom_assign_to": employee' in text
    assert "Project Core Team Assignment" in text
    assert "Salary Slip" not in text and "salary" not in text.lower()


def test_employee_client_and_hook_are_additive():
    js = JS.read_text(encoding="utf-8")
    hooks = HOOKS.read_text(encoding="utf-8")
    assert "get_employee_project_insights" in js
    assert "Project Roles" in js
    assert "_qorg_employee_assets.append" in hooks
    assert 'doctype_js["Employee"] = _qorg_employee_assets' in hooks
    assert "provision_employee_insights" in hooks


def test_core_team_child_rows_use_parent_permissions():
    text = API.read_text(encoding="utf-8")
    assert 'frappe.get_all(\n            "Project Core Team Assignment"' in text
    assert 'frappe.has_permission("Project", "read", row.project)' in text
