from pathlib import Path
ROOT = Path(__file__).resolve().parents[4]


def test_task_extension_hooks_standard_load_before_first_paint_with_fallback():
    source = (ROOT / "qorg/public/js/project_task_employee_extension.js").read_text()
    assert 'get_event_handler?.("Project", "load_tasks_tab")' in source
    assert 'class QOrgProjectTaskList extends Base' in source
    assert 'options.columns.splice' in source
    assert 'options.get_page = async' in source
    assert 'frappe.ui.EmbeddedList = Base' in source
    assert 'using the standard list' in source
    assert 'await originalLoadTasksTab(frm)' in source


def test_shared_components_and_filters_use_semantic_theme_classes():
    expected = {
        "islands/src/shared/StandardList.vue": "qorg-themed-list-row",
        "islands/src/shared/SectionCard.vue": "qorg-themed-card",
        "islands/src/shared/KpiCards.vue": "qorg-themed-kpi-card",
        "islands/src/document_cycles/Root.vue": "qorg-themed-filter-grid",
    }
    for relative, marker in expected.items():
        assert marker in (ROOT / relative).read_text()


def test_runtime_css_maps_semantic_components_to_design_system_tokens():
    source = (ROOT / "qorg/public/css/qorg_theme_runtime.css").read_text()
    for token in (
        "--qorg-themed-card-bg",
        "--qorg-themed-control-bg",
        "--qorg-themed-hover-bg",
        "--qorg-themed-selected-bg",
        "--qorg-themed-focus",
        ".qorg-themed-list-row:hover",
        ".qorg-task-employee-filter",
    ):
        assert token in source
    assert "var(--qorg-menu-hover-bg" in source
    assert "var(--qorg-desk-card-radius" in source
