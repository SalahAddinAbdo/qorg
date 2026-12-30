import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.procurement_contracting.contract_engine import (
    validate_framework_call_off, refresh_framework_consumption, lock_framework,
)


class FrameworkCallOff(Document):
    def validate(self):
        validate_framework_call_off(self)
        if self.docstatus == 0:
            if self.purchase_order:
                frappe.throw(_("Create the Purchase Order from the submitted Framework Call Off."))
            self.status = "Draft"

    def before_submit(self):
        self.status = "Validated"

    def on_submit(self):
        refresh_framework_consumption(self)

    def before_cancel(self):
        lock_framework(self.framework_agreement)
        if self.purchase_order:
            status = frappe.db.get_value("Purchase Order", self.purchase_order, "docstatus", for_update=True)
            if status is not None and status != 2:
                frappe.throw(_("Cancel or remove the linked Purchase Order before cancelling this call-off."))
        self.status = "Cancelled"

    def on_cancel(self):
        refresh_framework_consumption(self)
