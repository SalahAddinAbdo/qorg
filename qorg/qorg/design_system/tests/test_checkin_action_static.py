import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def test_checkin_setting_is_next_to_language_setting():
    path = ROOT / "qorg/qorg/doctype/q_org_design_system_settings/q_org_design_system_settings.json"
    data = json.loads(path.read_text())
    order = data["field_order"]
    assert order.index("show_checkin_action") == order.index("show_language_action") + 1
    field = next(field for field in data["fields"] if field.get("fieldname") == "show_checkin_action")
    assert field["fieldtype"] == "Check"
    assert field["default"] == "0"


def test_checkin_action_opens_attendance_safely_in_new_tab():
    js = (ROOT / "qorg/public/js/qorg_checkin_action.js").read_text()
    assert 'window.open("/mobile-attendance", "_blank", "noopener,noreferrer")' in js
    assert "if (tab) tab.opener = null" in js
    assert 'id: "checkin"' in js
    assert 'icon: "checkin"' in js
    assert 'variant: "checkin"' in js
    assert 'const LABEL = __("Checkin")' in js
    assert 'const TOOLTIP = __("Open web attendance")' in js


def test_checkin_action_is_gated_by_settings_and_included_in_desk_assets():
    js = (ROOT / "qorg/public/js/qorg_checkin_action.js").read_text()
    api = (ROOT / "qorg/qorg/design_system/api.py").read_text()
    hooks = (ROOT / "qorg/hooks.py").read_text()
    rail = (ROOT / "qorg/public/js/qorg_action_rail.js").read_text()
    css = (ROOT / "qorg/public/css/qorg_action_rail.css").read_text()
    assert "show_checkin_action" in js and 'unregister("checkin")' in js
    assert '"show_checkin_action": bool(settings.show_checkin_action)' in api
    assert "/assets/qorg/js/qorg_checkin_action.js" in hooks
    assert "checkin: '<svg" in rail
    assert ".qorg-action-rail__action.is-checkin" in css
