import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.procurement_contracting.doctype_validators import validate_framework
from qorg.qorg.procurement_contracting.contract_engine import framework_consumption, lock_framework, validate_framework_origin
from qorg.qorg.workflow.provisioning import has_active_workflow


class FrameworkAgreement(Document):
    def validate(self):
        validate_framework(self)
        if self.docstatus == 0 and not has_active_workflow(self.doctype):
            self.status = "Draft"

    def before_submit(self):
        validate_framework_origin(self)
        self.consumed_amount = 0
        self.status = "Active"

    def before_update_after_submit(self):
        lock_framework(self.name)
        self.consumed_amount = framework_consumption(self.name)
        if self.status not in ("Active", "Suspended", "Expired", "Closed"):
            frappe.throw(_("Select a valid submitted agreement status."))
        previous = self.get_doc_before_save()
        if previous and previous.status in ("Expired", "Closed") and self.status != previous.status:
            frappe.throw(_("An expired or closed agreement cannot be reopened in place."))
        validate_framework(self)

    def before_cancel(self):
        lock_framework(self.name)
        if frappe.db.get_value("Framework Call Off", {"framework_agreement": self.name, "docstatus": 1}, "name", for_update=True):
            frappe.throw(_("Cancel submitted call-offs before cancelling their agreement."))
        self.status = "Cancelled"
