"""Read-only progress and return metrics for journey evidence documents."""
from __future__ import annotations

import frappe

from qorg.qorg.experience.domain_operational_metrics import get_operational_metrics, operational_state

PERCENT_FIELDS = {
    "Purchase Order": ("per_received", "per_billed"),
    "Sales Order": ("per_delivered", "per_billed"),
}
AMOUNT_FIELDS = {
    "Purchase Invoice": ("grand_total", "outstanding_amount", "paid_amount"),
    "Sales Invoice": ("grand_total", "outstanding_amount", "paid_amount"),
    "Payment Entry": ("paid_amount", "received_amount", "total_allocated_amount", "unallocated_amount"),
    "Expense Claim": ("total_claimed_amount", "total_sanctioned_amount", "total_amount_reimbursed", "total_advance_amount"),
}
RETURN_FIELDS = {
    "Purchase Receipt": ("is_return", "return_against"),
    "Purchase Invoice": ("is_return", "return_against"),
    "Delivery Note": ("is_return", "return_against"),
    "Sales Invoice": ("is_return", "return_against"),
}


def _available_fields(doctype, candidates):
    meta = frappe.get_meta(doctype)
    return [fieldname for fieldname in candidates if meta.has_field(fieldname)]


def get_document_metrics(doctype, name):
    if not frappe.db.exists("DocType", doctype) or not frappe.db.exists(doctype, name):
        return {}
    if not frappe.has_permission(doctype, "read", name):
        return {}
    candidates = tuple(dict.fromkeys(PERCENT_FIELDS.get(doctype, ()) + AMOUNT_FIELDS.get(doctype, ()) + RETURN_FIELDS.get(doctype, ())))
    fields = _available_fields(doctype, candidates)
    values = frappe.db.get_value(doctype, name, fields, as_dict=True) if fields else {}
    values = values or {}
    result = get_operational_metrics(doctype, name)
    for fieldname in PERCENT_FIELDS.get(doctype, ()):
        if fieldname in values and values.get(fieldname) is not None:
            result[fieldname] = max(0.0, min(100.0, float(values.get(fieldname) or 0)))
    for fieldname in AMOUNT_FIELDS.get(doctype, ()):
        if fieldname in values and values.get(fieldname) is not None:
            result[fieldname] = float(values.get(fieldname) or 0)
    if "is_return" in values:
        result["is_return"] = bool(values.get("is_return"))
    if values.get("return_against"):
        result["return_against"] = values.return_against
    return result


def completion_from_metrics(doctype, metrics):
    operational = operational_state(doctype, metrics)
    if operational:
        return operational
    if metrics.get("is_return"):
        return "returned"
    percent_fields = PERCENT_FIELDS.get(doctype, ())
    percentages = [metrics.get(fieldname) for fieldname in percent_fields if fieldname in metrics]
    if percentages:
        if all(value >= 99.999 for value in percentages):
            return "completed"
        if any(value > 0 for value in percentages):
            return "partial"
    if "outstanding_amount" in metrics and "grand_total" in metrics:
        total = abs(metrics.get("grand_total") or 0)
        outstanding = abs(metrics.get("outstanding_amount") or 0)
        if total and outstanding <= 0.005:
            return "completed"
        if total and outstanding < total:
            return "partial"
    if metrics.get("total_allocated_amount", 0) > 0 and metrics.get("unallocated_amount", 0) > 0:
        return "partial"
    return None
