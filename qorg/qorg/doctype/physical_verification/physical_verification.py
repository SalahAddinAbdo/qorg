import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime
from qorg.qorg.inventory_asset_custody.verification_service import validate_verification, before_cancel_verification, require_complete_counts


class PhysicalVerification(Document):
    def validate(self):
        validate_verification(self)

    def before_submit(self):
        require_complete_counts(self)

    def on_submit(self):
        self.db_set({"approval_status":"Approved", "approved_by":frappe.session.user, "approved_on":now_datetime()})

    def before_cancel(self):
        before_cancel_verification(self)

    def on_cancel(self):
        self.db_set("approval_status", "Cancelled")
