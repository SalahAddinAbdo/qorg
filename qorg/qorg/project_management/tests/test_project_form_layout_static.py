import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def _project_fields():
    return {
        row["fieldname"]: row
        for row in json.loads((ROOT / "qorg/qorg/project_management/project_issue_custom_fields.json").read_text())["Project"]
    }


def test_editable_funding_inputs_are_in_details_and_team_table_is_full_width():
    fields = _project_fields()
    assert fields["qorg_project_planning_section"]["insert_after"] == "custom_donor_reference_number"
    assert fields["custom_project_currency"]["insert_after"] == "qorg_project_planning_section"
    assert fields["custom_initial_concept_estimate"]["insert_after"] == "custom_project_currency"
    assert fields["custom_submitted_proposal_amount"]["insert_after"] == "qorg_project_planning_column_2"
    assert fields["custom_funding_approval_date"]["insert_after"] == "custom_submitted_proposal_amount"
    assert fields["qorg_project_team_section"]["insert_after"] == "custom_funding_approval_date"
    assert fields["custom_project_core_team"]["insert_after"] == "qorg_project_team_section"
    assert fields["custom_project_core_team"]["fieldtype"] == "Table"


def test_runtime_reconciliation_matches_project_form_source_layout():
    source = (ROOT / "qorg/qorg/layout_closure/runtime_reconciliation.py").read_text()
    for marker in (
        "qorg_project_planning_section",
        "qorg_project_planning_column_2",
        "qorg_project_team_section",
        "custom_project_core_team",
    ):
        assert marker in source


def test_document_cycle_filters_use_three_column_grid():
    source = (ROOT / "islands/src/document_cycles/Root.vue").read_text()
    assert 'md:grid-cols-3' in source
    assert source.index('v-model="cycle"') < source.index('v-model="status"') < source.index('v-model="stage"')


def test_task_extension_scopes_constructor_interception_to_standard_render():
    source = (ROOT / "qorg/public/js/project_task_employee_extension.js").read_text()
    assert "setup(frm)" in source
    assert "frm.events?.render_tasks" in source
    assert "frm.events.render_tasks = enhancedRenderTasks" in source
    assert "class QOrgProjectTaskList extends Base" in source
    assert "finally" in source and "frappe.ui.EmbeddedList = Base" in source
    assert "using the standard list" in source

