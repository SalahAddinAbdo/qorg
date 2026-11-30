from pathlib import Path

SOURCE = Path(__file__).parents[1] / "insights_api.py"


def test_island_adapter_is_read_only_and_permission_gated():
    text = SOURCE.read_text(encoding="utf-8")
    assert '_require_project_read(project)' in text
    assert 'frappe.has_permission("Project", "read", project)' in text
    assert 'frappe.get_list("Task"' in text
    assert 'frappe.get_list(' in text and '"Budget Line"' in text
    assert '.insert(' not in text and '.save(' not in text and 'frappe.delete_doc' not in text


def test_assignment_uses_qorg_employee_source_of_truth():
    text = SOURCE.read_text(encoding="utf-8")
    assert '"custom_assign_to"' in text
    assert '"custom_user_id"' in text
    assert '"employee_name"' in text
    assert '"user_id"' in text
    assert '"_assign"' in text  # supplementary Frappe metadata only
    assert '"ToDo"' not in text


def test_finance_reuses_canonical_engines():
    text = SOURCE.read_text(encoding="utf-8")
    assert 'commitment_snapshot' in text
    assert 'get_posted_actual' in text
    assert 'available_balance' in text


def test_count_queries_follow_frappe_v16_select_rules():
    api = SOURCE.read_text(encoding="utf-8")
    overview = (SOURCE.parent / "overview_api.py").read_text(encoding="utf-8")
    assert "count(name) as count" not in api
    assert "count(name) as count" not in overview
