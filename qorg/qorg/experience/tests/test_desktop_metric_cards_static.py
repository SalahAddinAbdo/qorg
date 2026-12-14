import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SETTINGS = json.loads((ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json").read_text())
SETTINGS_JS = (ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.js").read_text()
HOME = (ROOT / "qorg/experience/home_service.py").read_text()
PRESENTATION = (ROOT / "qorg/experience/workspace_presentation.py").read_text()
DESKTOP = (ROOT / "public/js/qorg_smart_desktop_v249.js").read_text()


def test_settings_reuses_workspace_metric_child_table():
    fields = {row["fieldname"]: row for row in SETTINGS["fields"]}
    field = fields["desktop_home_metrics"]
    assert field["fieldtype"] == "Table"
    assert field["options"] == "Workspace Presentation Metric"
    assert field["depends_on"] == "eval:doc.desktop_home_enabled && doc.desktop_home_show_attention"


def test_metric_filters_use_doctype_metadata_in_settings():
    assert 'frm.fields_dict.desktop_home_metrics' in SETTINGS_JS
    assert 'frappe.model.with_doctype(row.doctype_name' in SETTINGS_JS
    assert 'filter_1_field' in SETTINGS_JS and 'filter_2_field' in SETTINGS_JS


def test_home_payload_uses_shared_permission_aware_metric_builder():
    assert 'from qorg.qorg.experience.workspace_presentation import build_metric_rows' in HOME
    assert 'settings.get("desktop_home_metrics")' in HOME
    assert '"desktop_metrics":desktop_metrics' in HOME
    assert "frappe.has_permission(doctype,'read')" in PRESENTATION
    assert 'frappe.get_list(doctype, filters=filters' in PRESENTATION and 'frappe.has_permission' in PRESENTATION


def test_desktop_renders_icons_filters_colors_and_click_actions():
    for token in ('c.desktop_metrics', 'm.icon', 'm.filters', 'm.click_action', 'qorg-home-metric--action', 'goMetric'):
        assert token in DESKTOP
