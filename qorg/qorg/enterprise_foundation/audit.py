from __future__ import annotations

from frappe.utils import now_datetime

from qorg.qorg.enterprise_foundation.constants import CRITICAL_DOCTYPES, OPERATING_MODES
from qorg.qorg.enterprise_foundation.features import FEATURE_MAP, resolve_feature_state


def audit_control_center(doc) -> list[dict]:
    findings = []
    for row in doc.models or []:
        if row.document_type in CRITICAL_DOCTYPES and row.requested_policy != "Enabled":
            findings.append({
                "severity": "Blocked",
                "category": "Critical Model",
                "reference_doctype": "DocType",
                "reference_name": row.document_type,
                "message": f"{row.document_type} is critical and cannot be disabled.",
                "suggested_action": "Keep the model enabled.",
                "detected_on": now_datetime(),
            })
        if row.requested_policy in ("Restricted", "Read Only", "Feature Disabled", "Deprecated") and row.record_count:
            findings.append({
                "severity": "Warning",
                "category": "Existing Data",
                "reference_doctype": "DocType",
                "reference_name": row.document_type,
                "message": f"{row.document_type} contains {row.record_count} records.",
                "suggested_action": "Preserve historical read access and review dependencies before applying.",
                "detected_on": now_datetime(),
            })
        if row.incoming_links and row.requested_policy in ("Feature Disabled", "Deprecated"):
            findings.append({
                "severity": "Warning",
                "category": "Dependency",
                "reference_doctype": "DocType",
                "reference_name": row.document_type,
                "message": f"{row.document_type} has {row.incoming_links} incoming Link fields.",
                "suggested_action": "Review linked workflows, reports, and forms.",
                "detected_on": now_datetime(),
            })
    return findings


def audit_company_settings(doc) -> list[str]:
    issues = []
    if doc.mobile_attendance_mode in ("Geofenced Attendance", "Field Attendance") and not doc.require_geolocation:
        issues.append("Geolocation is required for the selected mobile attendance mode.")
    if doc.mobile_attendance_mode == "Disabled" and doc.require_geolocation:
        issues.append("Mobile attendance controls are active while mobile attendance is disabled.")

    for row in doc.features or []:
        resolved = resolve_feature_state(doc.company, row.feature_key)
        minimum_mode = FEATURE_MAP.get(row.feature_key, {}).get("minimum_mode")
        if (
            row.feature_state == "Enabled"
            and minimum_mode in OPERATING_MODES
            and resolved["operating_mode"] in OPERATING_MODES
            and OPERATING_MODES.index(resolved["operating_mode"]) < OPERATING_MODES.index(minimum_mode)
        ):
            issues.append(
                f"{row.feature_label} requires {minimum_mode}, but resolves to "
                f"{resolved['operating_mode']}, so the extension remains inactive."
            )
        if row.effective_from and row.effective_to and row.effective_from > row.effective_to:
            issues.append(f"{row.feature_label} has an Effective From date later than Effective To.")
    return issues
