from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def test_api_is_post_only_server_owned_idempotent_and_serialized():
    source = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    assert '@frappe.whitelist(methods=["POST"])' in source
    assert "employee_for_user()" in source
    assert "now_datetime()" in source
    mixin = (ROOT / "qorg/qorg/attendance/employee_checkin.py").read_text()
    assert "validate_location" in mixin
    assert "qorg_client_request_id" in source
    assert "for update" in source
    assert "ignore_permissions=True" in source


def test_attendance_uses_standard_hrms_location_models_without_duplication():
    source = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert 'frappe.get_meta("Shift Assignment")' in source
    assert '"shift_location"' in source
    assert '"status": "Active"' in source
    assert 'frappe.get_meta("Shift Location")' in source
    assert '"latitude"' in source and '"longitude"' in source and '"checkin_radius"' in source
    assert "distance_m" in source


def test_custom_fields_are_app_owned_and_layout_has_three_columns():
    source = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    assert '"module": "QOrg"' in source
    assert '"is_system_generated": 1' in source
    assert "qorg_period_column" in source
    assert "qorg_certification_column" in source
    assert "Employee Attendance Location Detail" in source
    assert 'initialize_single_defaults("HR Settings"' in source


def test_mobile_page_inherits_standard_and_qorg_theme_layers():
    html = (ROOT / "qorg/www/mobile-attendance/index.html").read_text()
    css = (ROOT / "qorg/public/css/mobile_attendance.css").read_text()
    assert '{% extends "templates/web.html" %}' in html
    assert "qorg-page-shell" in html and "qorg-card" in html
    for token in ("--qorg-web-section-gap", "--qorg-web-card-radius", "--primary-color", "--card-bg"):
        assert token in css
    assert "@media (max-width: 760px)" in css


def test_migration_preserves_business_data_before_removing_legacy_artifacts():
    source = (ROOT / "qorg/qorg/attendance/migration.py").read_text()
    assert "_copy_column_values" in source
    assert "qorg_allowed_attendance_locations" in source
    assert "Mobile Attendance Dashboard" in source
    assert "Mobile Attendance Submit" in source


def test_multiple_assignments_and_employee_locations_are_unioned():
    source = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert "def _active_shift_assignment_locations" in source
    assert "limit_page_length=0" in source
    assert "or_filters" in source
    assert "def _active_employee_locations" in source
    assert "employee_locations + assignment_locations" in source
    assert "min(valid, key=lambda item: item[0])" in source
    assert "Primary Location controls display/reporting order only" in source


def test_employee_location_periods_allow_return_transfers_without_overlap():
    source = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert "def _windows_overlap" in source
    assert "overlapping active periods" in source
    assert "Only one primary attendance location may be active for the same period" in source


def test_hrms_geofence_extension_is_scoped_and_preserves_standard_sources():
    mixin = (ROOT / "qorg/qorg/attendance/employee_checkin.py").read_text()
    hooks = (ROOT / "qorg/hooks.py").read_text()
    assert 'self.get("qorg_source") != "Web Attendance"' in mixin
    assert "super().validate_distance_from_shift_location()" in mixin
    assert "validate_location(" in mixin
    assert 'extend_doctype_class.setdefault("Employee Checkin"' in hooks


def test_attendance_extension_does_not_write_hrms_or_payroll_control_fields():
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    mixin = (ROOT / "qorg/qorg/attendance/employee_checkin.py").read_text()
    combined = api + mixin
    for assignment in (
        "doc.shift =", "doc.shift_actual_start =", "doc.shift_actual_end =",
        "doc.offshift =", "doc.attendance =", "doc.skip_auto_attendance =",
    ):
        assert assignment not in combined
    feature_hooks = (ROOT / "qorg/hooks.py").read_text().split("# Extend only Secure Web Attendance geofencing")[1]
    assert '"Salary Slip"' not in feature_hooks
    assert '"Payroll Entry"' not in feature_hooks


def test_user_visible_labels_are_professional_not_app_branded():
    source = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    for label in (
        "Attendance and Time Allocation", "Attendance Location Policy",
        "Attendance Verification", "Project and Funding Time Allocation",
        "Verified Attendance Location",
    ):
        assert label in source
    for obsolete in ("QOrg Attendance and Timesheets", "QOrg Attendance Policy", "QOrg Attendance Audit", "Humanitarian Time Allocation"):
        assert obsolete not in source


def test_secure_web_attendance_is_opt_in_and_standard_shift_locations_remain_usable():
    fields = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    service = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert '"Enable Secure Web Attendance"' in fields
    assert 'qorg_enable_web_attendance", "Enable Secure Web Attendance", "Check", "qorg_web_attendance_section", default="0"' in fields
    assert "if radius == 0:" in service
    assert "Preserve standard HRMS behavior when geofencing is not configured" in service


def test_log_direction_is_scoped_to_hrms_shift_window():
    service = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert "get_actual_start_end_datetime_of_shift" in service
    assert 'filters["time"] = ["between"' in service
    assert "timings.actual_start" in service and "timings.actual_end" in service


def test_geofence_is_validated_once_during_standard_document_validation():
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    mixin = (ROOT / "qorg/qorg/attendance/employee_checkin.py").read_text()
    assert "validate_location" not in api
    assert "validate_location" in mixin
    assert "doc.insert(ignore_permissions=True)" in api


def test_location_permission_recovery_covers_major_browser_families():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    html = (ROOT / "qorg/www/mobile-attendance/index.html").read_text()
    for marker in (
        "safari-ios", "safari-macos", "chrome-ios", "chrome-android",
        "firefox", "edge", "navigator.permissions", "window.isSecureContext",
        "PERMISSION_DENIED", "POSITION_UNAVAILABLE", "TIMEOUT",
    ):
        assert marker in js
    assert "data-location-help" in html
    assert "data-location-retry" in html
    assert "Try location again" in html


def test_location_permission_is_required_before_attendance_submission():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert "navigator.geolocation.getCurrentPosition" in js
    assert 'const coordinates = await position()' in js
    assert 'await call("qorg.qorg.attendance.api.submit"' in js
    assert js.index('const coordinates = await position()') < js.index('await call("qorg.qorg.attendance.api.submit"')


def test_mobile_countdown_uses_server_clock_and_updates_without_refresh():
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert '"server_epoch_ms": int(time.time() * 1000)' in api
    assert "cooldownEndsAtMs" in js
    assert "setInterval(updateLiveState, 1000)" in js
    assert 'document.addEventListener("visibilitychange"' in js

def test_mobile_dashboard_exposes_operational_employee_details_and_out_style():
    html = (ROOT / "qorg/www/mobile-attendance/index.html").read_text()
    css = (ROOT / "qorg/public/css/mobile_attendance.css").read_text()
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    for marker in ("data-branch", "data-shift", "data-current-status", "data-next-action", "data-last-activity", "data-location"):
        assert marker in html and marker in js
    assert ".qa-primary.qa-check-out" in css
    assert "--red-500" in css


def test_web_attendance_setting_is_fail_closed_and_gates_endpoint_and_employee_ui():
    services = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    employee_js = (ROOT / "qorg/public/js/employee_attendance_locations.js").read_text()
    assert '_hr_setting("qorg_enable_web_attendance", 0)' in services
    assert "if not web_attendance_enabled():" in api
    assert "qorg_enable_web_attendance" in employee_js
    assert 'frm.toggle_display("qorg_attendance_locations_section", enabled)' in employee_js

def test_attendance_hooks_are_additive_and_standard_hrms_fields_are_not_written():
    hooks = (ROOT / "qorg/hooks.py").read_text()
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    mixin = (ROOT / "qorg/qorg/attendance/employee_checkin.py").read_text()
    assert 'extend_doctype_class.setdefault("Employee Checkin", [])' in hooks
    assert 'super().validate_distance_from_shift_location()' in mixin
    combined = api + mixin
    for assignment in ("doc.shift =", "doc.attendance =", "doc.skip_auto_attendance ="):
        assert assignment not in combined


def test_active_shift_requirement_is_provisioned_enabled_by_default():
    fields = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    assert '"qorg_require_active_shift_for_checkin"' in fields
    assert '"Require Active Shift for Employee Checkin"' in fields
    assert 'default="1"' in fields
    assert "submitted active Shift Assignment" in fields


def test_active_shift_requirement_covers_all_employee_checkin_sources_additively():
    services = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    mixin = (ROOT / "qorg/qorg/attendance/employee_checkin.py").read_text()
    assert 'super().validate()' in mixin
    assert 'validate_active_shift_for_checkin(self)' in mixin
    assert 'self.get("qorg_source")' not in mixin.split("def validate(self):", 1)[1].split("def validate_distance", 1)[0]
    assert '"docstatus": 1' in services
    assert '"start_date": ["<=", attendance_date]' in services
    assert 'getdate(end_date) < attendance_date' in services
    assert 'meta.has_field("status")' in services
    assert 'meta.has_field("disabled")' in services
    assert '"cancelled", "canceled"' in services


def test_active_shift_requirement_accepts_any_matching_assignment_and_can_be_disabled():
    services = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    assert '_hr_setting("qorg_require_active_shift_for_checkin", 1)' in services
    assert 'if not require_active_shift_for_checkin()' in services
    assert 'for assignment in assignments:' in services
    assert 'return assignment' in services
    assert 'return None' in services


def test_dashboard_preflights_active_shift_without_requesting_location():
    api=(ROOT/'qorg/qorg/attendance/api.py').read_text(); service=(ROOT/'qorg/qorg/attendance/services.py').read_text(); js=(ROOT/'qorg/public/js/mobile_attendance.js').read_text()
    assert '"readiness": active_shift_readiness' in api
    assert '"ACTIVE_SHIFT_REQUIRED"' in service
    assert 'if (busy || dashboardData?.readiness?.allowed === false) return' in js
    assert 'if (!readiness.allowed)' in js and 'hideLocationHelp()' in js

def test_expected_location_policy_failures_are_persistent_and_not_popup_dependent():
    api=(ROOT/'qorg/qorg/attendance/api.py').read_text(); service=(ROOT/'qorg/qorg/attendance/services.py').read_text(); js=(ROOT/'qorg/public/js/mobile_attendance.js').read_text()
    assert 'class LocationValidationError(AttendancePolicyError)' in service
    assert 'code = "LOCATION_VALIDATION_FAILED"' in service
    assert 'except AttendancePolicyError as exc' in api
    assert 'frappe.clear_messages()' in api
    assert 'if (result?.ok === false)' in js
    assert 'showStatus(result.error?.title' in js

def test_ready_and_normal_refresh_are_removed_but_failure_retry_and_background_sync_remain():
    html=(ROOT/'qorg/www/mobile-attendance/index.html').read_text(); js=(ROOT/'qorg/public/js/mobile_attendance.js').read_text()
    assert 'Ready. Location and official server time will be verified.' not in js
    assert 'data-refresh' not in html and 'data-load-retry hidden' in html
    assert 'find("[data-load-retry]").hidden = false' in js
    assert 'document.addEventListener("visibilitychange"' in js
    assert 'window.addEventListener("pageshow"' in js
    assert 'window.addEventListener("online"' in js

def test_attendance_status_labels_are_neutral_and_unbranded():
    sources='\n'.join((ROOT/path).read_text() for path in ('qorg/www/mobile-attendance/index.html','qorg/public/js/mobile_attendance.js','qorg/qorg/attendance/api.py','qorg/qorg/attendance/services.py'))
    for visible in ('QOrg active shift','QOrg location','QORG_ACTIVE_SHIFT_REQUIRED'):
        assert visible not in sources
    assert 'Active shift required' in sources
    assert 'Attendance location not authorized' in sources


def test_location_policy_throw_receives_error_type_outside_format_arguments():
    source=(ROOT/'qorg/qorg/attendance/services.py').read_text()
    assert 'round(strictest, 1), LocationValidationError' not in source
    assert 'round(radius), LocationValidationError' not in source
    assert source.count('LocationValidationError,\n        )') >= 2
