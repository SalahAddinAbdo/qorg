from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]
def test_contract():
 s=(ROOT/'qorg/public/js/project_task_employee_extension.js').read_text()
 assert 'const pending = Promise.all' in s and 'if (frm.tasks_list !== pending) return' in s and 'return pending' in s
 assert 'frm.events.render_tasks = renderTasks' in s and 'async function renderTasks' not in s and 'frappe.ui.EmbeddedList =' not in s
 assert 'fieldname: "qorg_employee"' in s and 'qorg-task-employee-filter' in s
def test_theme_dom_contract():
 s=(ROOT/'islands/src/shared/theme.css').read_text()
 for x in ('data-slot="list-row"','data-slot="content"','data-slot="item"','data-highlighted','data-state="checked"'): assert x in s
