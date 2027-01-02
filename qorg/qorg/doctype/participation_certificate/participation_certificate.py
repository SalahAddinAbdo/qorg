import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate, now_datetime


class ParticipationCertificate(Document):
    def validate(self):
        previous = self.get_doc_before_save()
        if previous and previous.engagement != self.engagement:
            frappe.throw(_("The linked Engagement cannot be changed after saving."))
        frappe.db.get_value("Participation Engagement", self.engagement, "name", for_update=True)
        engagement = frappe.get_doc("Participation Engagement", self.engagement)
        engagement.check_permission("read")
        if engagement.docstatus != 1 or engagement.status != "Completed":
            frappe.throw(_("Certificate can be issued only for a completed engagement."))
        if previous and previous.status == "Revoked" and self.status != "Revoked":
            frappe.throw(_("Create a new certificate instead of reopening a revoked certificate."))
        if previous and previous.status == "Issued" and self.status not in ("Issued", "Revoked"):
            frappe.throw(_("An issued certificate must be revoked rather than returned to draft."))
        if self.status == "Revoked" and (not previous or previous.status not in ("Issued", "Revoked")):
            frappe.throw(_("Only an issued certificate can be revoked."))
        if self.status != "Revoked" and frappe.db.exists("Participation Certificate", {
            "engagement": self.engagement, "status": ["!=", "Revoked"], "name": ["!=", self.name or ""],
        }):
            frappe.throw(_("This engagement already has a non-revoked certificate."))
        # Identity and attendance are controlled by the completed engagement.
        for field in ("external_person", "participation_type", "role_title", "start_date", "end_date"):
            self.set(field, engagement.get(field))
        self.hours_completed = engagement.completed_hours
        self.issue_date = self.issue_date or nowdate()
        if engagement.exit_date and getdate(self.issue_date) < getdate(engagement.exit_date):
            frappe.throw(_("Certificate Issue Date cannot be before the engagement exit date."))
        if previous and previous.status in ("Issued", "Revoked") and getdate(previous.issue_date) != getdate(self.issue_date):
            frappe.throw(_("The original certificate issue date cannot be changed."))
        if self.status == "Revoked":
            if not (self.revocation_reason or "").strip():
                frappe.throw(_("Revocation Reason is required."))
            if previous.status == "Revoked":
                self.revoked_on, self.revoked_by = previous.revoked_on, previous.revoked_by
            else:
                self.revoked_on, self.revoked_by = now_datetime(), frappe.session.user
        else:
            self.revoked_on, self.revoked_by = None, None

    def on_update(self):
        if self.status == "Issued":
            frappe.db.set_value("Participation Engagement", self.engagement, {
                "certificate": self.name, "certificate_issued": 1, "certificate_date": self.issue_date,
            }, update_modified=False)
        elif self.status == "Revoked" and frappe.db.get_value("Participation Engagement", self.engagement, "certificate") == self.name:
            frappe.db.set_value("Participation Engagement", self.engagement, {
                "certificate": None, "certificate_issued": 0, "certificate_date": None,
            }, update_modified=False)
