from __future__ import annotations

from collections import defaultdict
import frappe
from frappe import _
from frappe.utils import flt

METHOD_FIELDS = {
    "Fixed Amount": ("qorg_unit_rate",),
    "Unit Rate": ("qorg_quantity", "qorg_unit_rate"),
    "Daily Rate": ("qorg_days", "qorg_unit_rate"),
    "Nightly Rate": ("qorg_nights", "qorg_unit_rate"),
    "Person Daily Rate": ("qorg_persons", "qorg_days", "qorg_unit_rate"),
    "Distance Rate": ("qorg_distance", "qorg_unit_rate"),
    "Percentage": ("qorg_reference_amount", "qorg_percentage"),
    "Manual Amount": ("qorg_requested_amount",),
    "No Cost": (),
}


def calculate_row(row):
    method = row.qorg_method or "Manual Amount"
    if method not in METHOD_FIELDS:
        frappe.throw(_("Unsupported Cost Method in row {0}: {1}.").format(row.idx, method))
    for field in ("qorg_quantity", "qorg_days", "qorg_nights", "qorg_persons", "qorg_distance", "qorg_percentage", "qorg_reference_amount", "qorg_unit_rate", "qorg_requested_amount", "qorg_approved_amount"):
        if flt(row.get(field)) < 0:
            frappe.throw(_("{0} cannot be negative in travel cost row {1}.").format(row.meta.get_label(field), row.idx))
    if flt(row.qorg_exchange_rate) <= 0:
        frappe.throw(_("Exchange Rate must be greater than zero in travel cost row {0}.").format(row.idx))
    if method == "Fixed Amount":
        calculated = flt(row.qorg_unit_rate)
    elif method == "Unit Rate":
        calculated = flt(row.qorg_quantity) * flt(row.qorg_unit_rate)
    elif method == "Daily Rate":
        calculated = flt(row.qorg_days) * flt(row.qorg_unit_rate)
    elif method == "Nightly Rate":
        calculated = flt(row.qorg_nights) * flt(row.qorg_unit_rate)
    elif method == "Person Daily Rate":
        calculated = flt(row.qorg_persons) * flt(row.qorg_days) * flt(row.qorg_unit_rate)
    elif method == "Distance Rate":
        calculated = flt(row.qorg_distance) * flt(row.qorg_unit_rate)
    elif method == "Percentage":
        if flt(row.qorg_percentage) > 100:
            frappe.throw(_("Percentage cannot exceed 100 in travel cost row {0}.").format(row.idx))
        calculated = flt(row.qorg_reference_amount) * flt(row.qorg_percentage) / 100
    elif method == "No Cost":
        calculated = 0
        if not row.qorg_zero_reason:
            frappe.throw(_("Zero Cost Reason is required in travel cost row {0}.").format(row.idx))
    else:
        calculated = flt(row.qorg_requested_amount)
    row.qorg_calculated_amount = flt(calculated, 2)
    # A newly constructed Frappe child row may contain None until database
    # serialization applies numeric defaults. Normalize at the source.
    row.qorg_requested_amount = flt(row.qorg_requested_amount)
    row.qorg_approved_amount = flt(row.qorg_approved_amount)
    if method != "Manual Amount" and not flt(row.qorg_requested_amount) and not row.qorg_optional_item:
        row.qorg_requested_amount = row.qorg_calculated_amount
    if flt(row.qorg_approved_amount) > flt(row.qorg_requested_amount) and not row.qorg_approval_remarks:
        frappe.throw(_("Approval Remarks are required when Approved Amount exceeds Requested Amount in row {0}.").format(row.idx))
    row.qorg_approval_variance = flt(row.qorg_approved_amount) - flt(row.qorg_requested_amount)
    rate = flt(row.qorg_exchange_rate)
    row.qorg_base_calculated = flt(row.qorg_calculated_amount * rate, 2)
    row.qorg_base_requested = flt(row.qorg_requested_amount * rate, 2)
    row.qorg_base_approved = flt(row.qorg_approved_amount * rate, 2)
    # Keep standard amount fields synchronized for native Frappe HR views and reports.
    row.total_amount = row.qorg_base_requested
    row.funded_amount = row.qorg_base_approved
    return row


def validate_funding(cost_rows, funding_rows, require_balanced=False):
    costs = {row.name: row for row in cost_rows}
    funded_by_cost = defaultdict(float)
    direct_by_cost = defaultdict(float)
    advance_by_cost = defaultdict(float)
    for row in funding_rows:
        cost = costs.get(row.cost_row)
        if not cost:
            frappe.throw(_("Funding row {0} references an unknown Cost Row.").format(row.idx))
        approved = flt(cost.qorg_base_approved)
        if flt(row.exchange_rate)<=0:
            frappe.throw(_("Funding exchange rate must be positive."))
        if row.settlement_method=="Employee Advance" and row.payment_responsibility!="Employee":
            frappe.throw(_("Employee Advance funding must be employee-responsible."))
        if row.funding_method == "Percentage":
            if flt(row.funding_percentage) < 0 or flt(row.funding_percentage) > 100:
                frappe.throw(_("Funding Percentage must be between 0 and 100 in row {0}.").format(row.idx))
            row.base_amount = flt(approved * flt(row.funding_percentage) / 100, 2)
            row.amount = flt(row.base_amount / flt(row.exchange_rate), 2) if flt(row.exchange_rate) else 0
        else:
            if flt(row.amount) < 0 or flt(row.exchange_rate) <= 0:
                frappe.throw(_("Funding Amount must be nonnegative and Exchange Rate positive in row {0}.").format(row.idx))
            row.base_amount = flt(row.amount) * flt(row.exchange_rate)
            row.funding_percentage = flt(row.base_amount / approved * 100, 4) if approved else 0
        funded_by_cost[row.cost_row] += flt(row.base_amount)
        if row.payment_responsibility == "Organization" or row.settlement_method == "Direct Payment":
            direct_by_cost[row.cost_row] += flt(row.base_amount)
        if row.settlement_method == "Employee Advance":
            advance_by_cost[row.cost_row] += flt(row.base_amount)
        if row.project and row.budget_line:
            linked = frappe.db.get_value("Budget Line", row.budget_line, "project")
            if linked and linked != row.project:
                frappe.throw(_("Budget Line project mismatch in funding row {0}.").format(row.idx))
    gaps = {}
    for name, cost in costs.items():
        approved = flt(cost.qorg_base_approved)
        funded = flt(funded_by_cost[name], 2)
        if funded > approved + 0.01:
            frappe.throw(_("Funding exceeds Approved Amount for cost row {0} by {1}.").format(cost.idx, flt(funded - approved, 2)))
        gap = flt(max(0, approved - funded), 2)
        gaps[name] = gap
        if require_balanced and gap and not cost.qorg_optional_item:
            frappe.throw(_("Cost row {0} has a funding gap of {1}.").format(cost.idx, gap))
        if advance_by_cost[name] and not cost.qorg_advance_eligible:
            frappe.throw(_("Cost row {0} is not eligible for Employee Advance.").format(cost.idx))
        if direct_by_cost[name] and not cost.qorg_direct_payment:
            frappe.throw(_("Cost row {0} is not marked for Direct Company Payment.").format(cost.idx))
    return {
        "funded_total": flt(sum(funded_by_cost.values()), 2),
        "funding_gap": flt(sum(gaps.values()), 2),
        "direct_paid": flt(sum(direct_by_cost.values()), 2),
        "employee_advance": flt(sum(advance_by_cost.values()), 2),
    }
