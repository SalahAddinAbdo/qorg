"""Read-only operational metrics for QOrg fleet, travel, asset and people records."""
from __future__ import annotations
from datetime import date
import frappe

RULES = {
    "Asset Custody": {"status": "custody_status", "dates": ("expected_return_date", "actual_return_date"), "flags": ("difference_found",), "links": ("incident", "asset_movement")},
    "Asset Incident": {"status": "incident_status", "dates": ("incident_date", "closed_on"), "flags": (), "links": ("asset", "asset_custody")},
    "Vehicle Request": {"status": "conflict_status", "dates": ("request_date", "required_from", "required_until"), "flags": (), "links": ("vehicle_trip",)},
    "Vehicle Trip": {"status": "trip_status", "dates": ("start_datetime", "end_datetime"), "flags": (), "links": ("vehicle_request",)},
    "Vehicle Inspection": {"status": "status", "dates": ("inspection_date",), "flags": ("requires_action",), "links": ("vehicle", "vehicle_trip")},
    "Trip Feedback": {"status": "status", "dates": ("feedback_date",), "flags": ("requires_follow_up",), "links": ("vehicle_trip",)},
    "Travel Fund": {"status": "status", "dates": ("posting_date",), "flags": ("employee_settlement_relevant",), "links": ("project", "funding_agreement"), "amounts": ("amount", "base_amount")},
    "Travel Report": {"status": "settlement_status", "dates": ("report_date", "report_due", "closed_on"), "flags": (), "links": ("travel_request", "vehicle_trip"), "amounts": ("approved_amount", "advance_amount", "claimed_amount", "payable_amount", "recoverable_amount")},
    "Training Need Request": {"status": "status", "dates": ("request_date",), "flags": (), "links": ("requested_for_employee", "training_event")},
    "Training Assessment": {"status": "status", "dates": ("assessment_date",), "flags": ("passed",), "links": ("training_event", "employee")},
    "Training Follow-up": {"status": "status", "dates": ("due_date", "completed_on"), "flags": ("additional_training_required", "manager_confirmed"), "links": ("training_event", "training_result", "recommended_action")},
    "Evaluation Assignment": {"status": "status", "dates": ("from_date", "to_date"), "flags": (), "links": ("evaluation_type", "employee", "appraisal")},
    "Participation Evaluation": {"status": "status", "dates": ("evaluation_date",), "flags": ("passed",), "links": ("employee", "training_event")},
    "Shared Cost Allocation Run": {"status": "run_status", "dates": ("posting_date",), "links": ("journal_entry", "reversal_journal_entry")},
    "Stock Handover": {"status": "handover_status", "dates": ("confirmation_datetime",), "links": ("stock_entry",)},
    "Physical Verification": {"status": "approval_status", "dates": (), "links": ("stock_reconciliation",)},
    "Accountability Case": {"status": "status", "dates": (), "links": ("project",)},
    "Investigation Case": {"status": "status", "dates": (), "links": ("accountability_case",)},
    "Corrective Action": {"status": "status", "dates": (), "links": ("accountability_case","investigation_case")},
    "Service Allowance Accrual": {"status": "operational_status", "dates": ("posting_date",), "flags": (), "links": ("journal_entry",), "amounts": ("total_gross_amount", "total_deductions", "total_net_payable")},
}

COMPLETED = {"completed", "closed", "returned", "approved", "paid", "settled", "posted", "converted", "acknowledged", "resolved", "verified effective"}
BLOCKED = {"blocked", "rejected", "damage review", "loss review", "overdue", "failed", "conflict"}
CANCELLED = {"cancelled", "canceled"}


def _fields(doctype, rule):
    meta = frappe.get_meta(doctype)
    wanted = [rule.get("status"), *rule.get("dates", ()), *rule.get("flags", ()), *rule.get("links", ()), *rule.get("amounts", ())]
    return [field for field in dict.fromkeys(wanted) if field and meta.has_field(field)]


def get_operational_metrics(doctype, name):
    rule = RULES.get(doctype)
    if not rule or not frappe.db.exists("DocType", doctype) or not frappe.db.exists(doctype, name):
        return {}
    if not frappe.has_permission(doctype, "read", name):
        return {}
    values = frappe.db.get_value(doctype, name, _fields(doctype, rule), as_dict=True) or {}
    result = {key: values.get(key) for key in values if values.get(key) not in (None, "")}
    for fieldname in rule.get("amounts", ()):
        if fieldname in values and values.get(fieldname) is not None:
            result[fieldname] = float(values.get(fieldname) or 0)
    due = result.get("expected_return_date") or result.get("due_date") or result.get("to_date")
    completed = result.get("actual_return_date") or result.get("completed_on")
    if due and not completed:
        due_date = frappe.utils.getdate(due)
        result["is_overdue"] = due_date < frappe.utils.getdate(frappe.utils.nowdate())
    return result


def operational_state(doctype, metrics):
    rule = RULES.get(doctype)
    if not metrics or not rule:
        return None
    status_field = rule.get("status")
    status = str(metrics.get(status_field) or "").strip().lower()
    if doctype == "Vehicle Request" and status != "conflict":
        return None
    if status in CANCELLED:
        return "cancelled"
    if status in COMPLETED:
        return "completed"
    if metrics.get("is_overdue"):
        return "blocked"
    if status in BLOCKED:
        return "blocked"
    if status in {"partially paid", "pending"}:
        return "partial"
    if status in {"recoverable", "reversed"}:
        return "returned"
    if status:
        return "active"
    return None
