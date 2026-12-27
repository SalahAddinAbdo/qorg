import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt


def validate_allowance(row):
    if flt(row.get("amount")) < 0:
        frappe.throw(_("Allowance Amount cannot be negative."))
    if flt(row.get("amount")) and not row.get("currency"):
        frappe.throw(_("Currency is required for a nonzero allowance."))


class ParticipationAllowance(Document):
    def validate(self):
        validate_allowance(self)
