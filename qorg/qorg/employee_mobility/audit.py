from __future__ import annotations

import frappe

REQUIRED_DOCTYPES = (
    "Time Permission Type", "Time Permission Policy", "Employee Time Permission", "Time Permission Ledger",
    "Travel Task", "Travel Companion", "Travel Fund", "Travel Settings", "Travel Result", "Travel Report",
    "Vehicle Request", "Vehicle Route", "Vehicle Passenger", "Vehicle Trip", "Vehicle Inspection",
    "Inspection Item", "Inspection Template", "Trip Fuel", "Trip Incident", "Trip Feedback",
    "Feedback Item", "Feedback Template", "Fleet Settings", "Driver Profile", "Driver Class",
)
REQUIRED_REPORTS = (
    "Time Balance", "Time Review", "Time Actions", "Travel Review", "Travel Finance",
    "Travel Settlement", "Travel Follow-up", "Vehicle Moves", "Vehicle Usage", "Driver Rating", "Fleet Actions",
)
REQUIRED_NOTIFICATIONS = (
    "Time Approval", "Time Result", "Time Exception", "Time Action", "Travel Approval", "Travel Ready",
    "Report Due", "Settlement Due", "Fleet Approval", "Trip Overdue", "Unsafe Vehicle", "Low Rating",
    "Vehicle Assignment", "Feedback Request",
)
REQUIRED_WORKFLOWS = {
    "Time Permission": "Employee Time Permission",
    "Travel Request Flow": "Travel Request",
    "Travel Report Flow": "Travel Report",
    "Vehicle Request Flow": "Vehicle Request",
    "Vehicle Trip Flow": "Vehicle Trip",
    "Vehicle Inspection Flow": "Vehicle Inspection",
    "Trip Feedback Flow": "Trip Feedback",
}
REQUIRED_TEMPLATES = ("Time Notice", "Travel Notice", "Fleet Notice")
REQUIRED_FIELDS = {
    "Travel Request": ("qorg_project", "qorg_branch", "qorg_approved_total", "qorg_funded_total", "qorg_funding_gap", "qorg_settlement_status"),
    "Employee Advance": ("qorg_travel_request", "qorg_project", "qorg_budget_line", "qorg_funding_agreement"),
    "Expense Claim": ("qorg_travel_request", "qorg_travel_report", "qorg_settlement_status", "custom_cost_distributions"),
    "Payment Entry": ("qorg_travel_request", "qorg_travel_report", "qorg_payment_purpose"),
    "Vehicle": ("qorg_operational_status", "qorg_asset", "qorg_capacity"),
    "Vehicle Log": ("qorg_vehicle_trip", "qorg_project"),
    "Trip Feedback": ("workflow_state", "custom_current_responsible_user", "custom_previous_responsible_user"),
}


def _check(kind: str, name: str, passed: bool, **details):
    row = {"type": kind, "name": name, "passed": bool(passed)}
    if details:
        row["details"] = details
    return row


def _doctype_fields(doctype: str) -> set[str]:
    if not frappe.db.exists("DocType", doctype):
        return set()
    return {field.fieldname for field in frappe.get_meta(doctype).fields if field.fieldname}


def _ledger_duplicates():
    if not frappe.db.exists("DocType", "Time Permission Ledger"):
        return []
    return frappe.db.sql(
        """select employee, source_doctype, source_name, source_event, count(*) total
        from `tabTime Permission Ledger`
        where docstatus = 1
        group by employee, source_doctype, source_name, source_event
        having count(*) > 1""",
        as_dict=True,
    )


def audit_runtime():
    """Return a read-only runtime acceptance snapshot. This function never provisions or mutates records."""
    checks = []

    for name in REQUIRED_DOCTYPES:
        checks.append(_check("DocType", name, frappe.db.exists("DocType", name)))

    for name in REQUIRED_REPORTS:
        checks.append(_check("Report", name, frappe.db.exists("Report", name)))

    for name in REQUIRED_NOTIFICATIONS:
        exists = frappe.db.exists("Notification", name)
        enabled = bool(frappe.db.get_value("Notification", name, "enabled")) if exists else False
        checks.append(_check("Notification", name, exists and enabled, exists=bool(exists), enabled=enabled))

    for name, doctype in REQUIRED_WORKFLOWS.items():
        row = frappe.db.get_value("Workflow", name, ["document_type", "workflow_state_field", "is_active"], as_dict=True)
        passed = bool(row and row.document_type == doctype and row.workflow_state_field == "workflow_state" and row.is_active)
        checks.append(_check("Workflow", name, passed, expected_doctype=doctype, actual=dict(row) if row else None))

    if frappe.db.exists("DocType", "Email Template"):
        for name in REQUIRED_TEMPLATES:
            checks.append(_check("Email Template", name, frappe.db.exists("Email Template", name)))

    for doctype, required in REQUIRED_FIELDS.items():
        actual = _doctype_fields(doctype)
        missing = sorted(set(required) - actual)
        checks.append(_check("Fields", doctype, not missing, required=list(required), missing=missing))

    duplicates = _ledger_duplicates()
    checks.append(_check("Integrity", "Unique Ledger Events", not duplicates, duplicates=[dict(row) for row in duplicates]))

    return {
        "site": frappe.local.site,
        "passed": all(row["passed"] for row in checks),
        "checks": checks,
        "read_only": True,
    }
