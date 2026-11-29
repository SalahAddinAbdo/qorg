from __future__ import annotations

from qorg.qorg.enterprise_foundation.idempotent_provisioning import create_custom_fields_if_changed
from qorg.qorg.enterprise_foundation.custom_fields import initialize_single_defaults


def _field(fieldname, label, fieldtype, insert_after, **kwargs):
    return {
        "fieldname": fieldname,
        "label": label,
        "fieldtype": fieldtype,
        "insert_after": insert_after,
        "module": "QOrg",
        "is_system_generated": 1,
        **kwargs,
    }


FIELDS = {
    "HR Settings": [
        _field("qorg_attendance_timesheet_tab", "Attendance and Time Allocation", "Tab Break", "allow_geolocation_tracking"),
        _field("qorg_web_attendance_section", "Secure Web Attendance", "Section Break", "qorg_attendance_timesheet_tab"),
        _field("qorg_enable_web_attendance", "Enable Secure Web Attendance", "Check", "qorg_web_attendance_section", default="0"),
        _field(
            "qorg_require_active_shift_for_checkin",
            "Require Active Shift for Employee Checkin",
            "Check",
            "qorg_enable_web_attendance",
            default="1",
            description="Prevents check-in or check-out unless the employee has a submitted active Shift Assignment covering the Employee Checkin date and time.",
        ),
        _field("qorg_attendance_cooldown_seconds", "Minimum Seconds Between Check-ins", "Int", "qorg_require_active_shift_for_checkin", default="180", non_negative=1, depends_on="eval:doc.qorg_enable_web_attendance"),
        _field("qorg_default_location_accuracy", "Default Maximum GPS Accuracy (m)", "Float", "qorg_attendance_cooldown_seconds", default="100", non_negative=1, depends_on="eval:doc.qorg_enable_web_attendance"),
        _field("qorg_attendance_settings_column", "", "Column Break", "qorg_default_location_accuracy"),
        _field("qorg_enable_time_allocation", "Enable Project and Funding Time Allocation", "Check", "qorg_attendance_settings_column", default="0"),
        _field("qorg_enforce_timesheet_variance", "Enforce Attendance Variance on Submit", "Check", "qorg_enable_time_allocation", default="0", depends_on="eval:doc.qorg_enable_time_allocation"),
        _field("qorg_timesheet_variance_tolerance", "Timesheet Variance Tolerance (Hours)", "Float", "qorg_enforce_timesheet_variance", default="0.25", non_negative=1, depends_on="eval:doc.qorg_enable_time_allocation && doc.qorg_enforce_timesheet_variance"),
        _field("qorg_require_timesheet_employee_certification", "Require Employee Certification before Submit", "Check", "qorg_timesheet_variance_tolerance", default="1", depends_on="eval:doc.qorg_enable_time_allocation"),
        _field("qorg_require_timesheet_supervisor_certification", "Require Supervisor Certification before Submit", "Check", "qorg_require_timesheet_employee_certification", default="1", depends_on="eval:doc.qorg_enable_time_allocation"),
    ],
    "Shift Location": [
        _field("qorg_attendance_policy_section", "Attendance Location Policy", "Section Break", "checkin_radius", collapsible=1),
        _field("qorg_maximum_location_accuracy", "Maximum GPS Accuracy (m)", "Float", "qorg_attendance_policy_section", default="100", non_negative=1, description="Maximum accepted browser GPS uncertainty in metres. Lower values are stricter."),
    ],
    "Employee": [
        _field("qorg_attendance_locations_section", "Additional Attendance Locations", "Section Break", "default_shift", collapsible=1),
        _field("qorg_allowed_attendance_locations", "Allowed Attendance Locations", "Table", "qorg_attendance_locations_section", options="Employee Attendance Location Detail", description="Additional date-effective locations accepted together with all active Shift Assignment locations. Primary Location controls display and reporting order only."),
    ],
    "Employee Checkin": [
        _field("qorg_attendance_audit_section", "Attendance Verification", "Section Break", "shift_actual_end", collapsible=1),
        _field("qorg_source", "Attendance Source", "Select", "qorg_attendance_audit_section", options="\nWeb Attendance\nFrappe HR Mobile\nERPNext Desk\nBiometric Device\nData Import\nManual", read_only=1, in_standard_filter=1),
        _field("qorg_attendance_location", "Verified Attendance Location", "Link", "qorg_source", options="Shift Location", read_only=1, in_standard_filter=1),
        _field("qorg_distance_from_location", "Distance from Location (m)", "Float", "qorg_attendance_location", read_only=1, precision="2"),
        _field("qorg_attendance_audit_column", "", "Column Break", "qorg_distance_from_location"),
        _field("qorg_location_accuracy", "GPS Accuracy (m)", "Float", "qorg_attendance_audit_column", read_only=1, precision="2"),
        _field("qorg_location_validation", "Location Validation", "Select", "qorg_location_accuracy", options="\nWithin Range\nOutside Range\nLow Accuracy\nLocation Unavailable", read_only=1, in_standard_filter=1),
        _field("qorg_client_request_id", "Client Request ID", "Data", "qorg_location_validation", read_only=1, unique=1, no_copy=1),
        _field("qorg_client_platform", "Client Platform", "Data", "qorg_client_request_id", read_only=1, no_copy=1),
    ],
    "Timesheet": [
        _field("qorg_humanitarian_time_section", "Project and Funding Time Allocation", "Section Break", "total_hours", collapsible=1),
        _field("qorg_apply_time_allocation", "Apply Project and Funding Allocation", "Check", "qorg_humanitarian_time_section", default="1"),
        _field("qorg_period_type", "Reporting Period", "Select", "qorg_apply_time_allocation", options="Weekly\nSemi-Monthly\nMonthly", default="Monthly", depends_on="eval:doc.qorg_apply_time_allocation"),
        _field("qorg_period_start", "Period Start", "Date", "qorg_period_type", read_only=1, depends_on="eval:doc.qorg_apply_time_allocation"),
        _field("qorg_period_end", "Period End", "Date", "qorg_period_start", read_only=1, depends_on="eval:doc.qorg_apply_time_allocation"),
        _field("qorg_period_column", "", "Column Break", "qorg_period_end"),
        _field("qorg_attendance_hours", "Submitted Attendance Hours", "Float", "qorg_period_column", read_only=1, precision="2"),
        _field("qorg_variance_hours", "Timesheet Variance", "Float", "qorg_attendance_hours", read_only=1, precision="2"),
        _field("qorg_unallocated_hours", "Unallocated Hours", "Float", "qorg_variance_hours", read_only=1, precision="2"),
        _field("qorg_certification_column", "", "Column Break", "qorg_unallocated_hours"),
        _field("qorg_allocation_complete", "Allocation Complete", "Check", "qorg_certification_column", read_only=1),
        _field("qorg_employee_certified", "Employee Certified", "Check", "qorg_allocation_complete"),
        _field("qorg_employee_certified_by", "Employee Certified By", "Link", "qorg_employee_certified", options="User", read_only=1),
        _field("qorg_employee_certified_on", "Employee Certified On", "Datetime", "qorg_employee_certified_by", read_only=1),
        _field("qorg_supervisor_certified", "Supervisor Certified", "Check", "qorg_employee_certified_on"),
        _field("qorg_supervisor_certified_by", "Supervisor Certified By", "Link", "qorg_supervisor_certified", options="User", read_only=1),
        _field("qorg_supervisor_certified_on", "Supervisor Certified On", "Datetime", "qorg_supervisor_certified_by", read_only=1),
        _field("qorg_certification_fingerprint", "Certification Fingerprint", "Data", "qorg_supervisor_certified_on", hidden=1, read_only=1, no_copy=1),
    ],
    "Timesheet Detail": [
        _field("qorg_time_category", "Time Category", "Select", "activity_type", options="Program Direct\nProgram Support\nShared Support\nAdministration\nFundraising\nTraining\nTravel\nLeave\nHoliday\nUnallocated", default="Program Direct", in_list_view=1),
        _field("qorg_cost_classification", "Cost Classification", "Select", "qorg_time_category", options="Direct\nIndirect\nShared\nNon-working", default="Direct", in_list_view=1),
        _field("qorg_branch", "Branch", "Link", "project", options="Branch", in_list_view=1),
        _field("qorg_funding_source", "Donor", "Link", "qorg_branch", options="Donor"),
        _field("qorg_funding_agreement", "Funding Agreement", "Link", "qorg_funding_source", options="Funding Agreement"),
        _field("qorg_cost_center", "Cost Center", "Link", "qorg_funding_agreement", options="Cost Center"),
        _field("qorg_is_direct_cost", "Direct Cost", "Check", "qorg_cost_center", default="1", read_only=1),
        _field("qorg_attendance_source", "Reconciliation Source", "Select", "qorg_is_direct_cost", options="Manual\nAttendance Reconciliation", default="Manual", read_only=1),
        _field("qorg_eligibility_status", "Funding Eligibility", "Select", "qorg_attendance_source", options="\nEligible\nReview Required\nNot Eligible", read_only=1, in_list_view=1),
    ],
}


def provision_attendance_and_timesheet():
    field_result = create_custom_fields_if_changed(FIELDS, update=True)
    default_result = initialize_single_defaults("HR Settings", FIELDS["HR Settings"])
    return {"custom_fields": field_result, "defaults": default_result}
