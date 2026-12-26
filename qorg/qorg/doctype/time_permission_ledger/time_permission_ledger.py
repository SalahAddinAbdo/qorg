import frappe
from frappe import _
from frappe.model.document import Document


class TimePermissionLedger(Document):
    def validate(self):
        frappe.db.get_value("Employee",self.employee,"name",for_update=True)
        if not frappe.db.exists("Employee",{"name":self.employee,"company":self.company}):frappe.throw(_("Ledger employee must belong to the company."))
        if not int(self.minutes or 0): frappe.throw(_("Minutes cannot be zero."))
        duplicate = frappe.db.exists("Time Permission Ledger", {"name": ["!=", self.name], "docstatus": 1,
            "employee": self.employee, "source_doctype": self.source_doctype, "source_name": self.source_name,
            "source_event": self.source_event})
        if duplicate: frappe.throw(_("Ledger entry already exists: {0}.").format(duplicate))
        if self.entry_type in ("Approved Usage","Expiry") and self.minutes > 0: frappe.throw(_("Approved Usage minutes must be negative."))
        if self.entry_type in ("Opening Allocation", "Periodic Allocation", "Carry Forward") and self.minutes < 0:
            frappe.throw(_("Allocation minutes must be positive."))

    def on_cancel(self):
        # Cancelled entries are excluded by get_balance. A positive reversal
        # on top of cancellation would credit the same usage twice.
        pass
