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
    settings = (ROOT / "qorg/qorg/attendance/settings.py").read_text()
    assert 'hr_setting("qorg_enable_web_attendance", 0)' in settings
    assert 'settings["web_attendance_enabled"] and settings["mobile_attendance_mode"] != "Disabled"' in services
    assert 'if not settings["web_attendance_enabled"] or settings["mobile_attendance_mode"] == "Disabled":' in api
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
    settings = (ROOT / "qorg/qorg/attendance/settings.py").read_text()
    assert 'hr_setting("qorg_require_active_shift_for_checkin", 1)' in settings
    assert 'if not require_active_shift_for_checkin(employee_company(employee))' in services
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

def test_checkout_requires_confirmation_and_cancel_does_not_submit():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert "function confirmCheckOut()" in js
    assert 'dashboardData?.next_log_type !== "OUT"' in js
    assert "frappe.confirm(" in js
    assert "if (!(await confirmCheckOut())) return" in js
    assert js.index("if (!(await confirmCheckOut())) return") < js.index("const coordinates = await position()")


def test_dashboard_loading_is_not_blocked_by_permission_inspection():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert "inspectPermission().finally(load)" not in js
    assert "void load();" in js
    assert "void inspectPermission();" in js
    assert js.index("void load();") < js.index("void inspectPermission();")


def test_success_updates_ui_before_background_reconciliation():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert "function applySuccessfulSubmission(result)" in js
    assert "applySuccessfulSubmission(result);" in js
    assert "void load({ force: true, silent: true });" in js
    assert js.index("applySuccessfulSubmission(result);") < js.index("void load({ force: true, silent: true });")
    assert "loadPromise" in js and "loadGeneration" in js


def test_location_request_reuses_recent_fix_with_bounded_timeout():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert "timeout: 15000" in js
    assert "maximumAge: 15000" in js


def test_all_runtime_attendance_messages_use_literal_translation_markers():
    services = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    api = (ROOT / "qorg/qorg/attendance/api.py").read_text()
    markers = (ROOT / "qorg/qorg/attendance/translation_markers.py").read_text()
    for title in (
        "Attendance unavailable",
        "Active shift required",
        "Attendance location not authorized",
    ):
        assert f'_("{title}")' in services
    assert "_(error_type.title)" not in services
    assert "_(exc.title)" not in api
    assert "def _attendance_metadata_translation_markers" in markers


def test_dynamic_custom_field_labels_descriptions_and_options_are_extractable():
    import ast

    provisioning = ROOT / "qorg/qorg/attendance/provisioning.py"
    marker_path = ROOT / "qorg/qorg/attendance/translation_markers.py"
    tree = ast.parse(provisioning.read_text())
    marker_tree = ast.parse(marker_path.read_text())
    marked = {
        call.args[0].value
        for call in ast.walk(marker_tree)
        if isinstance(call, ast.Call)
        and isinstance(call.func, ast.Name)
        and call.func.id == "_"
        and call.args
        and isinstance(call.args[0], ast.Constant)
    }
    required = set()
    for call in ast.walk(tree):
        if not (isinstance(call, ast.Call) and isinstance(call.func, ast.Name) and call.func.id == "_field"):
            continue
        if len(call.args) >= 2 and isinstance(call.args[1], ast.Constant) and call.args[1].value:
            required.add(call.args[1].value)
        for keyword in call.keywords:
            if keyword.arg in {"description", "options"} and isinstance(keyword.value, ast.Constant):
                required.update(value for value in keyword.value.value.splitlines() if value)
    assert required <= marked


def test_public_page_waits_for_frappe_call_api_before_initial_dashboard_request():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert "function waitForFrappeApi(timeoutMs = 10000)" in js
    assert 'typeof window.frappe?.call === "function"' in js
    assert "await waitForFrappeApi();" in js
    assert "await window.frappe.call" in js
    assert "=> frappe.call({ method" not in js


def test_checkout_confirmation_has_safe_public_page_fallback():
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    assert 'typeof window.frappe?.confirm === "function"' in js
    assert "resolve(window.confirm(message))" in js


def test_employee_image_is_rendered_with_initial_fallback():
    service = (ROOT / "qorg/qorg/attendance/services.py").read_text()
    page = (ROOT / "qorg/www/mobile-attendance/index.html").read_text()
    js = (ROOT / "qorg/public/js/mobile_attendance.js").read_text()
    css = (ROOT / "qorg/public/css/mobile_attendance.css").read_text()
    assert '"image"' in service
    assert "data-avatar-image" in page and "data-avatar-fallback" in page
    assert "if (employee.image)" in js
    assert "avatarImage.src = employee.image" in js
    assert "avatarImage.onload" in js and "avatarImage.onerror" in js
    assert "object-fit:cover" in css
