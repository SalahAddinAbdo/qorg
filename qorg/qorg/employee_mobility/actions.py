from __future__ import annotations

import json
import frappe
from frappe import _
from frappe.utils import now_datetime, get_datetime, flt
from qorg.qorg.employee_mobility.time_state import is_closed


def _ensure_ready(doc):
    if doc.docstatus != 1 or is_closed(doc):
        frappe.throw(_("Only open submitted permissions can be processed."))
    if doc.reconciliation_status not in ("Matched", "Exceeded", "Not Required"):
        frappe.throw(_("Complete reconciliation before processing."))
    if doc.processing_status != "Pending":
        frappe.throw(_("This permission is already processed."))


def create_leave(doc):
    _ensure_ready(doc)
    if doc.treatment != "Convert to Leave" or not doc.excess_minutes:
        frappe.throw(_("No leave conversion is required."))
    if doc.leave_application and frappe.db.get_value("Leave Application",doc.leave_application,"docstatus") in (0,1):
        existing=frappe.get_doc("Leave Application",doc.leave_application);existing.check_permission("read");return existing
    # HRMS natively supports days and half-days, not arbitrary minute values.
    half_shift=(get_datetime(doc.shift_end)-get_datetime(doc.shift_start)).total_seconds()/120
    if abs(flt(doc.excess_minutes)-half_shift)>0.001:
        frappe.throw(_("Excess does not equal half a shift. Review manually; no automatic half-day leave was created."))
    policy = frappe._dict(json.loads(doc.policy_snapshot or "{}"))
    if not policy.leave_type:
        frappe.throw(_("The policy has no Leave Type."))
    leave = frappe.get_doc({
        "doctype": "Leave Application", "employee": doc.employee, "leave_type": policy.leave_type,
        "from_date": doc.permission_date, "to_date": doc.permission_date, "half_day": 1,
        "half_day_date": doc.permission_date,
        "description": _("Generated from time permission {0}; excess {1} minutes.").format(doc.name, doc.excess_minutes),
    })
    leave.insert()
    _mark(doc, leave.doctype, leave.name)
    return leave


def create_payroll(doc):
    _ensure_ready(doc)
    if doc.treatment != "Payroll Deduction" or not doc.excess_minutes:
        frappe.throw(_("No payroll deduction is required."))
    if doc.payroll_reference and frappe.db.get_value(doc.payroll_doctype,doc.payroll_reference,"docstatus") in (0,1):
        existing=frappe.get_doc(doc.payroll_doctype,doc.payroll_reference);existing.check_permission("read");return existing
    policy = frappe._dict(json.loads(doc.policy_snapshot or "{}"))
    if not policy.salary_component or not policy.hourly_rate:
        frappe.throw(_("Salary Component and Hourly Deduction Rate are required."))
    if flt(policy.hourly_rate)<=0 or frappe.db.get_value("Salary Component",policy.salary_component,"type")!="Deduction":
        frappe.throw(_("Configure a positive rate and a Deduction Salary Component."))
    if frappe.db.exists("Salary Slip",{"employee":doc.employee,"company":doc.company,"start_date":["<=",doc.permission_date],"end_date":[">=",doc.permission_date],"docstatus":1}):
        frappe.throw(_("Payroll is already submitted for this date. Review through the next authorized payroll adjustment."))
    amount = float(policy.hourly_rate) * float(doc.excess_minutes or 0) / 60.0
    additional = frappe.get_doc({
        "doctype": "Additional Salary", "employee": doc.employee, "salary_component": policy.salary_component,
        "payroll_date": doc.permission_date, "amount": abs(amount), "type": "Deduction", "company": doc.company,
        "ref_doctype": doc.doctype, "ref_docname": doc.name,
    })
    additional.insert()
    _mark(doc, additional.doctype, additional.name)
    return additional


def waive(doc, notes=None):
    _ensure_ready(doc)
    if any(dt and name and frappe.db.exists(dt,{"name":name,"docstatus":["<",2]}) for dt,name in (("Leave Application",doc.leave_application),(doc.payroll_doctype,doc.payroll_reference))):
        frappe.throw(_("Cancel or remove the pending processing document before waiving."))
    if not notes or not str(notes).strip():frappe.throw(_("Waiver reason is required."))
    frappe.db.set_value(doc.doctype, doc.name, {
        "processing_status": "Waived", "permission_status": "Ready to Close", "processing_notes": notes or _("Waived by {0}.").format(frappe.session.user),
        "processed_on": now_datetime(), "processed_by": frappe.session.user,
    })


def _mark(doc, doctype, name):
    values = {"processing_status": "Pending", "permission_status": "Action Pending"}
    if doctype == "Leave Application": values["leave_application"] = name
    else: values.update(payroll_doctype=doctype, payroll_reference=name)
    frappe.db.set_value(doc.doctype, doc.name, values)
