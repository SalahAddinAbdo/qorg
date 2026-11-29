from __future__ import annotations

from qorg.qorg.attendance.services import validate_active_shift_for_checkin, validate_location


class AttendanceLocationValidationMixin:
    """Extend HRMS geofencing only for Secure Web Attendance records.

    HRMS still runs validate_active_employee, duplicate protection, fetch_shift,
    geolocation mapping, Auto Attendance linkage, and every other standard
    Employee Checkin behavior. Other check-in sources use the untouched HRMS
    shift-location validation through ``super()``.
    """

    def validate(self):
        # Preserve the complete HRMS Employee Checkin lifecycle first, then
        # apply QOrg's optional organization-wide shift-assignment policy.
        super().validate()
        validate_active_shift_for_checkin(self)

    def validate_distance_from_shift_location(self):
        if self.get("qorg_source") != "Web Attendance":
            return super().validate_distance_from_shift_location()

        result = validate_location(
            self.employee,
            self.latitude,
            self.longitude,
            self.get("qorg_location_accuracy"),
            self.time,
        )
        self.qorg_attendance_location = result.location
        self.qorg_distance_from_location = result.distance
        self.qorg_location_validation = "Within Range"
