import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[3]
META = json.loads((ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json").read_text())
CONTROLLER = (ROOT / "qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.py").read_text()
SERVICE = (ROOT / "qorg/experience/home_service.py").read_text()
JS = (ROOT / "public/js/qorg_smart_desktop_v223.js").read_text()

def test_desktop_home_fields_have_defaults_and_consumers():
    fields = {field["fieldname"]: field for field in META["fields"]}
    expected = {
        "desktop_home_enabled":"1", "desktop_home_layout":"Executive", "desktop_home_backdrop":"Silk",
        "desktop_home_color_strength":"Subtle", "desktop_home_show_photo":"1", "desktop_home_show_company":"1",
        "desktop_home_show_search":"1", "desktop_home_hide_navbar_search":"1",
        "desktop_home_show_attention":"1", "desktop_home_metric_limit":"4",
        "desktop_home_show_quick_actions":"1", "desktop_home_quick_action_limit":"6",
        "desktop_home_app_columns":"4", "desktop_home_tablet_columns":"3", "desktop_home_mobile_columns":"2",
    }
    for name, default in expected.items():
        assert fields[name]["default"] == default
        assert name in SERVICE
        assert name in JS

def test_numeric_settings_are_server_validated():
    for name in ("desktop_home_metric_limit", "desktop_home_quick_action_limit", "desktop_home_app_columns", "desktop_home_tablet_columns", "desktop_home_mobile_columns"):
        assert name in CONTROLLER

def test_settings_order_matches_fields_without_duplicates():
    fields = [field["fieldname"] for field in META["fields"]]
    assert len(fields) == len(set(fields))
    assert META["field_order"] == fields

def test_disabled_experience_still_returns_desktop_home_controls():
    assert '"desktop_home": _desktop_home_settings()' in SERVICE
