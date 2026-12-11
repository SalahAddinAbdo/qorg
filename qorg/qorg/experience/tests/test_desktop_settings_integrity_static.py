import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
SETTINGS = json.loads((ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json").read_text())
SETTINGS_JS = (ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.js").read_text()
SETTINGS_PY = (ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.py").read_text()
DESKTOP = (ROOT / "public/js/qorg_smart_desktop_v249.js").read_text()


def test_desktop_fields_have_consistent_dependencies_and_labels():
    fields = {row["fieldname"]: row for row in SETTINGS["fields"]}
    assert fields["desktop_home_show_attention"]["label"] == "Show Metric Cards"
    assert fields["desktop_home_metric_limit"]["label"] == "Metric Card Limit"
    assert fields["desktop_home_quick_action_limit"]["label"] == "Shortcut Limit"
    assert fields["desktop_home_metrics"]["options"] == "Workspace Presentation Metric"
    for name in ("desktop_home_layout", "desktop_home_backdrop", "desktop_home_color_strength", "desktop_home_show_photo", "desktop_home_show_company", "desktop_home_show_search", "desktop_home_show_attention", "desktop_home_show_quick_actions", "desktop_home_app_columns", "desktop_home_tablet_columns", "desktop_home_mobile_columns"):
        assert fields[name]["depends_on"] == "desktop_home_enabled"


def test_current_desktop_cache_is_invalidated_after_settings_save():
    assert 'sessionStorage.removeItem("qorg.desktop.home.v249")' in SETTINGS_JS


def test_runtime_version_markers_match():
    assert 'version:"2.4.14"' in DESKTOP
    assert 'dataset.qorgSmartDesktop="2.4.14"' in DESKTOP


def test_server_validates_all_desktop_controls():
    for token in ("_validate_desktop_home", "_validate_desktop_shortcuts", "_validate_desktop_metrics", "desktop_home_metric_limit", "desktop_home_quick_action_limit", "desktop_home_app_columns", "desktop_home_tablet_columns", "desktop_home_mobile_columns"):
        assert token in SETTINGS_PY
    for token in ("Invalid filter field", "Report is required", "Workspace is required", "Two valid custom colors", "Desktop Shortcut"):
        assert token in SETTINGS_PY
