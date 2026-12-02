import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class TimePermissionPolicy(Document):
    def validate(self):
        if self.effective_to and getdate(self.effective_to) < getdate(self.effective_from):
            frappe.throw(_("Effective To cannot be before Effective From."))
        for field in ("max_minutes_request", "max_minutes_day", "max_minutes_week", "max_minutes_month", "max_requests_period", "carry_forward_minutes", "grace_minutes", "allocation_minutes", "expiry_days"):
            if int(self.get(field) or 0) < 0: frappe.throw(_("{0} cannot be negative.").format(self.meta.get_label(field)))
        if self.allocation_day and not 1 <= int(self.allocation_day) <= 28:
            frappe.throw(_("Allocation Day must be between 1 and 28."))
        if self.allow_carry_forward and not self.carry_forward_minutes:
            frappe.throw(_("Carry Forward Limit is required when carry forward is enabled."))
        if self.excess_treatment == "Convert to Leave" and not self.leave_type: frappe.throw(_("Leave Type is required."))
        if self.excess_treatment == "Payroll Deduction" and (not self.salary_component or not self.hourly_rate):
            frappe.throw(_("Salary Component and Hourly Deduction Rate are required."))
        self._validate_overlap()

    def _validate_overlap(self):
        rows = frappe.get_all("Time Permission Policy", filters={"name": ["!=", self.name], "docstatus": ["<", 2], "active": 1,
            "company": self.company, "permission_type": self.permission_type, "priority": self.priority}, fields=["*"])
        scope = ("branch", "department", "employment_type", "employee")
        for other in rows:
            if any((self.get(field) or "") != (other.get(field) or "") for field in scope): continue
            other_end = getdate(other.effective_to) if other.effective_to else getdate("9999-12-31")
            self_end = getdate(self.effective_to) if self.effective_to else getdate("9999-12-31")
            if getdate(self.effective_from) <= other_end and getdate(other.effective_from) <= self_end:
                frappe.throw(_("Policy conflicts with {0}.").format(frappe.bold(other.name)))
