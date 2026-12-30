from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import cint
from frappe.model.document import Document


class EmployeeSignature(Document):
    def validate(self):
        if self.is_employee not in ("Yes", "No"):
            frappe.throw(_("Select whether the signer is an employee."))

        if self.is_employee == "Yes":
            if not self.employee_ref:
                frappe.throw(_("Employee is required for employee signatures."))
            employee = frappe.db.get_value(
                "Employee", self.employee_ref,
                ["employee_name", "designation", "cell_number", "user_id"], as_dict=True,
            )
            if not employee:
                frappe.throw(_("Selected Employee does not exist."))
            if not employee.user_id:
                frappe.throw(_("The selected Employee must have a linked User ID."))
            self.full_name = employee.employee_name
            self.user_id = employee.user_id
            self.designation = employee.designation
            self.phone_number = employee.cell_number
        else:
            self.employee_ref = None
            self.full_name = (self.full_name or "").strip()
            if not self.full_name:
                frappe.throw(_("Full Name is required for non-employee signatures."))
            if not self.user_id:
                frappe.throw(_("User ID is required for non-employee signatures."))
        if not frappe.db.exists("User", self.user_id):
            frappe.throw(_("Selected User ID does not exist."))

        if cint(self.is_default) and not cint(self.disabled):
            duplicate = frappe.db.exists(self.doctype,
                {"user_id": self.user_id, "is_default": 1, "disabled": 0, "name": ["!=", self.name or ""]})
            if duplicate:
                frappe.throw(_("Only one active default signature is allowed per user."))
