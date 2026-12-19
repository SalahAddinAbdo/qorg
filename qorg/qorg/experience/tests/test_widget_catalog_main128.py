"""Optional catalog never mutates user page settings or duplicates widget keys."""
import ast
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

def test_catalog_safe_shape():
    tree=ast.parse((ROOT/'widget_catalog.py').read_text())
    catalog=next(n for n in tree.body if isinstance(n,ast.Assign) and any(isinstance(t,ast.Name) and t.id=='CATALOG' for t in n.targets))
    rows=ast.literal_eval(catalog.value)
    assert 30 <= len(rows) <= 45
    assert len({r[0] for r in rows})==len(rows)
    assert {'List','Chart','Table'} <= {r[3] for r in rows}
    assert all(r[8] in ('my-work-center','executive-brief') for r in rows)
    assert any(r[5]=='custom_user_id' for r in rows)
    assert any(r[5]=='owner' for r in rows)

def test_provision_is_additive_and_does_not_modify_settings():
    source=(ROOT/'widget_catalog.py').read_text()
    assert "frappe.db.exists('Widget Definition',{'widget_key':key})" in source
    assert 'insert(ignore_permissions=True)' in source
    assert 'Experience Settings' not in source
    assert 'frappe.db.set_value' not in source
    assert 'docstatus' in source

def test_catalog_is_hooked_after_install_and_migrate():
    source=(ROOT.parent.parent/'hooks.py').read_text()
    assert 'qorg.qorg.experience.widget_catalog.provision_catalog' in source
    assert 'for _lifecycle in (after_install, after_migrate)' in source

def test_all_registered_my_work_provider_keys_are_cataloged():
    import ast
    text=(ROOT/'widget_catalog.py').read_text()
    tree=ast.parse(text)
    rows=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
              and any(isinstance(t,ast.Name) and t.id=='WORK_PROVIDER_CATALOG' for t in n.targets))
    keys={row[0] for row in rows}
    assert keys=={'todo','workflow','current_responsibility','workflow_current_user',
                  'owned_workflow_drafts','evaluation_assignments','budget_alerts',
                  'project_activities','project_deliverables'}
    assert "if row['work_provider_key'] in available" in text


def test_no_duplicate_builtin_todo_widget():
    import ast
    tree=ast.parse((ROOT/'widget_catalog.py').read_text())
    rows=next(ast.literal_eval(n.value) for n in tree.body if isinstance(n,ast.Assign)
              and any(isinstance(t,ast.Name) and t.id=='CATALOG' for t in n.targets))
    assert 'my_open_todos' not in {r[0] for r in rows}
    assert "my_work_assignments" in (ROOT/'widget_registry.py').read_text()
