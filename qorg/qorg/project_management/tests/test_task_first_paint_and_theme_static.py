from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]

def test_task_extension_preserves_first_paint_contract():
    source = (ROOT / "qorg/public/js/project_task_employee_extension.js").read_text()
    assert "function renderTasks(frm)" in source
    assert "const pending = Promise.all" in source
    assert "if (frm.tasks_list !== pending) return" in source
    assert "frm.events.render_tasks = renderTasks" in source
    assert 'label: __("Assigned Employee")' in source
    assert "qorg-task-employee-filter" in source
    assert "frappe.ui.EmbeddedList =" not in source

def test_island_theme_css_is_bundled_and_uses_global_contracts():
    index = (ROOT / "islands/src/shared/index.js").read_text()
    css = (ROOT / "islands/src/shared/theme.css").read_text()
    assert 'import "./theme.css";' in index
    assert ":host" in css
    assert 'data-slot="list-row"' in css
    assert 'data-slot="item"' in css
    assert "--qorg-island-source-hover-bg" in css

def test_desk_employee_filter_is_covered_by_generic_control_adapter():
    adapter = (ROOT / "qorg/public/css/qorg_component_theme_adapter.css").read_text()
    assert ".control-input input.form-control" in adapter
    assert ".awesomplete > ul > li" in adapter
    assert "tasks_html" not in adapter
