import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import now_datetime
from qorg.qorg.inventory_asset_custody.verification_service import validate_verification, before_cancel_verification


class PhysicalVerification(Document):
    def validate(self):
        validate_verification(self)

    def before_submit(self):
        if not self.snapshot_locked or not self.snapshot_digest or not self.items:
            frappe.throw(_("Load and lock a valid snapshot before submission."))
        if any(not r.count_confirmed for r in self.items):
            frappe.throw(_("Confirm every physical count, including zero counts."))
        if self.recount_required:
            frappe.throw(_("Complete required recount before submission."))

    def on_submit(self):
        self.db_set({"approval_status":"Approved", "approved_by":frappe.session.user, "approved_on":now_datetime()})

    def before_cancel(self):
        before_cancel_verification(self)

    def on_cancel(self):
        self.db_set("approval_status", "Cancelled")
