from pathlib import Path

ROOT = Path(__file__).parents[3]
JS = ROOT / "public" / "js" / "project_insights.js"
CSS = ROOT / "public" / "css" / "project_insights.css"
PROVISIONING = Path(__file__).parents[1] / "insights_provisioning.py"
HOOKS = ROOT / "hooks.py"


def test_project_tabs_are_provisioned_idempotently():
    text = PROVISIONING.read_text(encoding="utf-8")
    for field in ("qorg_operations_tab", "qorg_finance_tab", "qorg_cycles_tab"):
        assert field in text
    assert "create_custom_fields_if_changed" in text


def test_client_uses_whitelisted_adapters_and_translation():
    text = JS.read_text(encoding="utf-8")
    assert "get_project_task_rows" in text
    assert "get_project_finance_summary" in text
    assert "get_project_document_cycles" in text
    assert "__(" in text
    assert "custom_assign_to" not in text  # client consumes the stable adapter contract


def test_assets_are_registered_without_replacing_other_project_code():
    hooks = HOOKS.read_text(encoding="utf-8")
    assert '_qorg_project_assets.append(_qorg_project_insights_js)' in hooks
    assert 'doctype_js["Project"] = _qorg_project_assets' in hooks
    assert 'project_insights.css' in hooks
    assert 'provision_project_insights' in hooks
    assert CSS.exists()


def test_operational_summary_is_loaded_from_permission_aware_api():
    client = JS.read_text(encoding="utf-8")
    api = (Path(__file__).parents[1] / "overview_api.py").read_text(encoding="utf-8")
    assert "get_project_operational_summary" in client
    assert 'frappe.has_permission("Project", "read", project)' in api
    for doctype in ("Task", "Project Workplan Activity", "Project Risk", "Project Progress Update"):
        assert f'"{doctype}"' in api
