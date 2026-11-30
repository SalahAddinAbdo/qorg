from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]

def test_task_extension_wraps_render_tasks_in_setup():
    source = (ROOT / "qorg/public/js/project_task_employee_extension.js").read_text()
    assert "setup(frm)" in source
    assert "frm.events?.render_tasks" in source
    assert "frm.events.render_tasks = enhancedRenderTasks" in source
    assert "options.columns.splice" in source
    assert "installEmployeeFilter" in source
    assert "frappe.ui.EmbeddedList = Base" in source

def test_island_theme_css_is_bundled_from_shared_index():
    index = (ROOT / "islands/src/shared/index.js").read_text()
    css = (ROOT / "islands/src/shared/theme.css").read_text()
    assert 'import "./theme.css";' in index
    assert "qorg-themed-card" in css
    assert "qorg-themed-list-row" in css
    assert "--qorg-menu-hover-bg" in css
    assert "--qorg-desk-card-radius" in css

def test_global_theme_css_styles_desk_employee_filter():
    css = (ROOT / "qorg/public/css/qorg_theme_runtime.css").read_text()
    assert ".qorg-task-employee-filter" in css
    assert "--qorg-themed-control-bg" in css
