import frappe
from frappe import _
from frappe.model.document import Document


class TimePermissionLedger(Document):
    def validate(self):
        if not int(self.minutes or 0): frappe.throw(_("Minutes cannot be zero."))
        duplicate = frappe.db.exists("Time Permission Ledger", {"name": ["!=", self.name], "docstatus": 1,
            "employee": self.employee, "source_doctype": self.source_doctype, "source_name": self.source_name,
            "source_event": self.source_event})
        if duplicate: frappe.throw(_("Ledger entry already exists: {0}.").format(duplicate))
        if self.entry_type == "Approved Usage" and self.minutes > 0: frappe.throw(_("Approved Usage minutes must be negative."))
        if self.entry_type in ("Opening Allocation", "Periodic Allocation", "Carry Forward") and self.minutes < 0:
            frappe.throw(_("Allocation minutes must be positive."))

    def on_cancel(self):
        if self.entry_type == "Usage Reversal": return
        event = f"reverse:{self.name}"
        if frappe.db.exists("Time Permission Ledger", {"employee": self.employee, "source_event": event, "docstatus": 1}): return
        reversal = frappe.get_doc({"doctype": self.doctype, "employee": self.employee, "posting_date": self.posting_date,
            "permission_type": self.permission_type, "entry_type": "Usage Reversal", "minutes": -self.minutes, "company": self.company,
            "policy": self.policy, "source_doctype": self.doctype, "source_name": self.name, "source_event": event,
            "reversal_of": self.name, "remarks": _("Reversal of {0}").format(self.name)})
        reversal.flags.ignore_permissions = True; reversal.insert(); reversal.submit()
