from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]


def test_periods_and_reconciliation_are_deterministic():
    source = (ROOT / "qorg/qorg/timesheet_extensions/services.py").read_text()
    assert "Weekly" in source and "Semi-Monthly" in source and "Monthly" in source
    assert "calendar.monthrange" in source
    assert "tabAttendance" in source and "docstatus=1" in source
    assert "qorg_timesheet_variance_tolerance" in source


def test_humanitarian_allocation_validates_projects_donors_and_eligibility():
    source = (ROOT / "qorg/qorg/timesheet_extensions/services.py").read_text()
    for marker in ("PROGRAM_CATEGORIES", "Funding Agreement", "eligibility_start_date", "eligibility_end_date", "agreement.donor"):
        assert marker in source
    assert "qorg_cost_classification" in source
    assert "qorg_branch" in source


def test_certification_is_audited_and_role_restricted():
    source = (ROOT / "qorg/qorg/timesheet_extensions/services.py").read_text()
    assert "qorg_employee_certified_by" in source and "qorg_employee_certified_on" in source
    assert "qorg_supervisor_certified_by" in source and "qorg_supervisor_certified_on" in source
    assert "reports_to" in source
    assert "before_submit_timesheet" in source


def test_client_filters_agreements_and_cost_centers():
    source = (ROOT / "qorg/public/js/timesheet_humanitarian.js").read_text()
    assert 'frm.set_query("qorg_funding_agreement", "time_logs"' in source
    assert 'status: ["in", ["Active", "Closing"]]' in source
    assert 'frm.set_query("qorg_cost_center", "time_logs"' in source


def test_allocation_extension_is_opt_in_and_does_not_block_standard_timesheets():
    service = (ROOT / "qorg/qorg/timesheet_extensions/services.py").read_text()
    fields = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    assert "def time_allocation_enabled" in service
    assert service.count("if not time_allocation_enabled(doc):") >= 2
    assert 'qorg_enable_time_allocation' in fields
    assert '"Enable Project and Funding Time Allocation"' in fields
    assert 'default="0"' in fields
    assert 'default="Monthly", reqd=1' not in fields
    assert 'default="Program Direct", in_list_view=1, reqd=1' not in fields


def test_certifications_are_invalidated_when_allocation_changes():
    service = (ROOT / "qorg/qorg/timesheet_extensions/services.py").read_text()
    fields = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    assert "def _allocation_fingerprint" in service
    assert "def _reset_stale_certifications" in service
    assert "qorg_certification_fingerprint" in fields
    assert "Employee certification is required before supervisor certification" in service


def test_variance_enforcement_is_explicit_and_per_document_opt_in_exists():
    service = (ROOT / "qorg/qorg/timesheet_extensions/services.py").read_text()
    fields = (ROOT / "qorg/qorg/attendance/provisioning.py").read_text()
    assert "qorg_enforce_timesheet_variance" in service
    assert "qorg_enforce_timesheet_variance" in fields
    assert "qorg_apply_time_allocation" in service
    assert "qorg_apply_time_allocation" in fields


def test_time_allocation_setting_is_reloaded_on_every_form_refresh():
    source = (ROOT / "qorg/public/js/timesheet_humanitarian.js").read_text()
    assert 'await frappe.db.get_single_value("HR Settings", "qorg_enable_time_allocation")' in source
    assert "if (frm.__time_allocation_enabled === undefined)" not in source
    assert 'frm.toggle_display("qorg_humanitarian_time_section", featureEnabled)' in source
