import ast, json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[3]

def test_attendance_has_one_canonical_settings_resolver():
 s=(ROOT/"attendance/settings.py").read_text();ast.parse(s)
 assert "HR Settings" in s and "get_company_effective_setting" in s
 assert "maximum_gps_accuracy" in s and "require_active_shift" in s

def test_web_api_resolves_company_before_policy_and_keeps_server_time():
 s=(ROOT/"attendance/api.py").read_text();ast.parse(s)
 assert s.index("employee = employee_for_user()") < s.index("_ensure_enabled(employee.company)")
 assert "official_time = now_datetime()" in s
 assert "cooldown_seconds(employee.company)" in s

def test_services_preserve_hrms_and_use_company_accuracy_fallback():
 s=(ROOT/"attendance/services.py").read_text();ast.parse(s)
 assert 'attendance_settings(employee_company(employee))["maximum_gps_accuracy"]' in s
 checkin=(ROOT/"attendance/employee_checkin.py").read_text()
 assert "super().validate()" in checkin and "super().validate_distance_from_shift_location()" in checkin

def test_unimplemented_attendance_fields_are_removed():
 d=json.loads((ROOT/"doctype/company_feature_settings/company_feature_settings.json").read_text()); fields={f["fieldname"]:f for f in d["fields"]}
 for name in ("allow_off_site_checkin","review_off_site_checkin","home_screen_shortcut"):
  assert name not in fields
 assert fields["require_geolocation"].get("default")=="1"
