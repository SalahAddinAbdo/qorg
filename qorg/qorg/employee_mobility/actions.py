from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import now_datetime


def _ensure_ready(doc):
    if doc.docstatus != 1:
        frappe.throw(_("Only submitted permissions can be processed."))
    if doc.reconciliation_status not in ("Matched", "Exceeded", "Not Required"):
        frappe.throw(_("Complete reconciliation before processing."))
    if doc.processing_status == "Completed":
        frappe.throw(_("This permission is already processed."))


def create_leave(doc):
    _ensure_ready(doc)
    if doc.leave_application:
        return frappe.get_doc("Leave Application", doc.leave_application)
    policy = frappe.get_doc("Time Permission Policy", doc.policy_reference)
    if not policy.leave_type:
        frappe.throw(_("The policy has no Leave Type."))
    leave = frappe.get_doc({
        "doctype": "Leave Application", "employee": doc.employee, "leave_type": policy.leave_type,
        "from_date": doc.permission_date, "to_date": doc.permission_date, "half_day": 1,
        "half_day_date": doc.permission_date,
        "description": _("Generated from time permission {0}; excess {1} minutes.").format(doc.name, doc.excess_minutes),
    })
    leave.flags.ignore_permissions = True
    leave.insert()
    _mark(doc, leave.doctype, leave.name)
    return leave


def create_payroll(doc):
    _ensure_ready(doc)
    if doc.payroll_reference:
        return frappe.get_doc(doc.payroll_doctype, doc.payroll_reference)
    policy = frappe.get_doc("Time Permission Policy", doc.policy_reference)
    if not policy.salary_component or not policy.hourly_rate:
        frappe.throw(_("Salary Component and Hourly Deduction Rate are required."))
    amount = float(policy.hourly_rate) * float(doc.excess_minutes or 0) / 60.0
    additional = frappe.get_doc({
        "doctype": "Additional Salary", "employee": doc.employee, "salary_component": policy.salary_component,
        "payroll_date": doc.permission_date, "amount": abs(amount), "type": "Deduction", "company": doc.company,
        "ref_doctype": doc.doctype, "ref_docname": doc.name,
    })
    additional.flags.ignore_permissions = True
    additional.insert()
    _mark(doc, additional.doctype, additional.name)
    return additional


def waive(doc, notes=None):
    _ensure_ready(doc)
    frappe.db.set_value(doc.doctype, doc.name, {
        "processing_status": "Waived", "processing_notes": notes or _("Waived by {0}.").format(frappe.session.user),
        "processed_on": now_datetime(), "processed_by": frappe.session.user,
    })


def _mark(doc, doctype, name):
    values = {"processing_status": "Completed", "processed_on": now_datetime(), "processed_by": frappe.session.user}
    if doctype == "Leave Application": values["leave_application"] = name
    else: values.update(payroll_doctype=doctype, payroll_reference=name)
    frappe.db.set_value(doc.doctype, doc.name, values)
