from __future__ import annotations

import importlib
import frappe

MODULES = (
    "qorg.qorg.employee_mobility.actions",
    "qorg.qorg.employee_mobility.api",
    "qorg.qorg.employee_mobility.audit",
    "qorg.qorg.employee_mobility.fleet_api",
    "qorg.qorg.employee_mobility.fleet_engine",
    "qorg.qorg.employee_mobility.fleet_fields",
    "qorg.qorg.employee_mobility.fleet_notify",
    "qorg.qorg.employee_mobility.fleet_permissions",
    "qorg.qorg.employee_mobility.fleet_setup",
    "qorg.qorg.employee_mobility.fleet_workflow",
    "qorg.qorg.employee_mobility.notifications",
    "qorg.qorg.employee_mobility.notify_setup",
    "qorg.qorg.employee_mobility.report_utils",
    "qorg.qorg.employee_mobility.indexes",
    "qorg.qorg.employee_mobility.print_setup",
    "qorg.qorg.employee_mobility.message_templates",
    "qorg.qorg.employee_mobility.migration",
    "qorg.qorg.employee_mobility.acceptance",
    "qorg.qorg.employee_mobility.rollback",
    "qorg.qorg.employee_mobility.permissions",
    "qorg.qorg.employee_mobility.policy",
    "qorg.qorg.employee_mobility.provisioning",
    "qorg.qorg.employee_mobility.reconcile",
    "qorg.qorg.employee_mobility.report_api",
    "qorg.qorg.employee_mobility.schedule",
    "qorg.qorg.employee_mobility.services",
    "qorg.qorg.employee_mobility.travel",
    "qorg.qorg.employee_mobility.travel_api",
    "qorg.qorg.employee_mobility.travel_fields",
    "qorg.qorg.employee_mobility.travel_setup",
    "hrms.hr.doctype.shift_assignment.shift_assignment",
)
METHODS = (
    "qorg.qorg.employee_mobility.api.reconcile",
    "qorg.qorg.employee_mobility.api.make_leave",
    "qorg.qorg.employee_mobility.api.make_payroll",
    "qorg.qorg.employee_mobility.api.waive",
    "qorg.qorg.employee_mobility.fleet_api.get_allocation_options",
    "qorg.qorg.employee_mobility.fleet_api.assign_request",
    "qorg.qorg.employee_mobility.fleet_api.make_trip",
    "qorg.qorg.employee_mobility.fleet_api.start_trip",
    "qorg.qorg.employee_mobility.fleet_api.return_trip",
    "qorg.qorg.employee_mobility.fleet_api.make_inspection",
    "qorg.qorg.employee_mobility.fleet_api.make_log",
    "qorg.qorg.employee_mobility.fleet_api.make_repair",
    "qorg.qorg.employee_mobility.fleet_api.get_feedback_template",
    "qorg.qorg.employee_mobility.fleet_api.get_inspection_template",
    "qorg.qorg.employee_mobility.fleet_api.make_maintenance",
    "qorg.qorg.employee_mobility.fleet_api.request_feedback",
    "qorg.qorg.employee_mobility.fleet_api.make_incident_actions",
    "qorg.qorg.employee_mobility.report_api.make_tasks",
    "qorg.qorg.employee_mobility.travel_api.mark_returned",
    "qorg.qorg.employee_mobility.travel_api.make_advance",
    "qorg.qorg.employee_mobility.travel_api.make_report",
    "qorg.qorg.employee_mobility.travel_api.make_claim",
    "qorg.qorg.employee_mobility.schedule.allocate_balances",
    "qorg.qorg.employee_mobility.provisioning.after_migrate",
)


def audit_imports():
    checks = []
    for module in MODULES:
        try:
            imported = importlib.import_module(module)
            if module.endswith("shift_assignment"):
                assert callable(getattr(imported, "get_employee_shift", None))
            checks.append({"path": module, "passed": True})
        except Exception as exc:
            checks.append({"path": module, "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    for method in METHODS:
        try:
            value = frappe.get_attr(method)
            checks.append({"path": method, "passed": callable(value)})
        except Exception as exc:
            checks.append({"path": method, "passed": False, "error": f"{type(exc).__name__}: {exc}"})
    return {"passed": all(row["passed"] for row in checks), "checks": checks}


def audit_notifications():
    expected = {
        "Time Approval": ("Employee Time Permission", "Value Change", "workflow_state"),
        "Time Result": ("Employee Time Permission", "Value Change", "workflow_state"),
        "Fleet Approval": ("Vehicle Request", "Value Change", "workflow_state"),
        "Trip Overdue": ("Vehicle Trip", "Minutes After", "planned_return"),
        "Unsafe Vehicle": ("Vehicle Inspection", "Value Change", "result"),
        "Low Rating": ("Trip Feedback", "Value Change", "follow_up_required"),
        "Vehicle Assignment": ("Vehicle Request", "Value Change", "vehicle"),
        "Feedback Request": ("Trip Feedback", "New", None),
        "Time Exception": ("Employee Time Permission", "Value Change", "reconciliation_status"),
        "Time Action": ("Employee Time Permission", "Value Change", "workflow_state"),
        "Travel Approval": ("Travel Request", "Value Change", "workflow_state"),
        "Travel Ready": ("Travel Request", "Value Change", "workflow_state"),
        "Report Due": ("Travel Report", "Days Before", "report_due"),
        "Settlement Due": ("Travel Request", "Value Change", "qorg_settlement_status"),
    }
    checks = []
    for name, (doctype, event, fieldname) in expected.items():
        row = frappe.db.get_value("Notification", name, ["document_type", "event", "value_changed", "date_changed", "datetime_changed", "enabled"], as_dict=True)
        actual_field = (row.value_changed or row.date_changed or row.datetime_changed) if row else None
        passed = bool(row and row.document_type == doctype and row.event == event and (fieldname is None or actual_field == fieldname) and row.enabled)
        checks.append({"name": name, "passed": passed, "actual": dict(row) if row else None})
    return {"passed": all(row["passed"] for row in checks), "checks": checks}
