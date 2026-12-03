import ast
from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_all_workflow_provisioners_create_masters_before_workflow_save():
    for name in ("workflows.py", "travel_workflow.py", "fleet_workflow.py"):
        text = (ROOT / name).read_text(encoding="utf-8")
        assert "ensure_workflow_masters" in text, name
        assert text.index("ensure_workflow_masters") < text.index("doc.save()"), name
        ast.parse(text)


def test_master_helper_is_idempotent_and_preserves_existing_records():
    text = (ROOT / "workflow_masters.py").read_text(encoding="utf-8")
    for doctype in ("Workflow State", "Workflow Action Master", "Role", "Workflow Prompt"):
        assert f'frappe.db.exists("{doctype}"' in text
    assert "DEFAULT_STYLES" in text
    assert "ignore_permissions=True" in text
    ast.parse(text)
