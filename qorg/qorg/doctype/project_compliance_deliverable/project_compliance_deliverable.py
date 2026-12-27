from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, nowdate

from qorg.qorg.project_management.settings import get_project_cycle_settings
from qorg.qorg.project_management.services.common import validate_dates, validate_team_employee, unique_child_rows
from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects, reconcile_deleted_document


class ProjectComplianceDeliverable(Document):
    def validate(self):
        validate_dates(self.reporting_period_start, self.reporting_period_end, "Reporting Period Start", "Reporting Period End")
        self.responsible_department = validate_team_employee(self.project, self.responsible_employee, "Responsible Employee")
        if self.review_responsible:
            self.review_department = validate_team_employee(self.project, self.review_responsible, "Review Responsible")
        unique_child_rows(self, "attachment_requirements", ("requirement_type", "requirement_title"), "Attachment Requirement")
        if self.status == "Cancelled" and int(self.docstatus) != 2:
            frappe.throw(_("Cancel the document using the standard Cancel action."))
        if self.status == "Approved" and int(self.docstatus) == 0:
            frappe.throw(_("Use the standard Submit action to approve the deliverable."))
        self._validate_delivery()
        self._monitor()

    def _validate_delivery(self, final=False):
        settings = get_project_cycle_settings()
        # Waived deliverables do not pretend to be submitted to a donor.
        if self.status == "Waived":
            if final and not (self.response_notes or self.response_reference or self.response_attachment):
                frappe.throw(_("Record the waiver authorization before submission."))
            return
        delivered = self.status in ("Awaiting Response", "Revision Required", "Approved")
        if (delivered or final) and not self.submission_date:
            frappe.throw(_("Submission Date is required for delivered or approved Deliverables."))
        if ((delivered and settings.require_mandatory_attachments_before_submission)
                or (final and settings.require_mandatory_attachments_before_approval)):
            missing = [row.idx for row in self.get("attachment_requirements") or [] if row.get("mandatory") and not row.get("attachment")]
            if missing:
                frappe.throw(_("Mandatory attachment requirements are incomplete."))

    def before_submit(self):
        if self.status in ("Rejected", "Revision Required", "Cancelled"):
            frappe.throw(_("Resolve the rejected or revision-required deliverable before submission."))
        self._validate_delivery(final=True)
        if self.status != "Waived":
            self.status = "Approved"
            self.approval_date = self.approval_date or nowdate()
        self._monitor()

    def _monitor(self):
        if self.status in ("Approved", "Waived", "Rejected", "Cancelled") and (int(self.docstatus) != 0 or self.status == "Rejected"):
            self.monitoring_status = self.status
            self.monitoring_days = 0
            self.monitoring_message = ""
            return
        if not self.submission_due_date:
            self.monitoring_status = "Not Assessed"
            self.monitoring_days = 0
            self.monitoring_message = ""
            return
        days = date_diff(self.submission_due_date, nowdate())
        self.monitoring_days = days
        settings = get_project_cycle_settings()
        self.monitoring_status = "Overdue" if days < 0 else ("Due Soon" if days <= int(settings.deliverable_due_soon_days or 7) else "Not Due")
        self.monitoring_message = _("Due in {0} day(s)").format(days) if days >= 0 else _("Overdue by {0} day(s)").format(abs(days))

    def on_update(self):
        if int(self.docstatus) == 0:
            reconcile_document_projects(self)

    def on_submit(self):
        reconcile_document_projects(self)

    def on_cancel(self):
        self.db_set({"status": "Cancelled", "monitoring_status": "Cancelled", "monitoring_days": 0})
        reconcile_document_projects(self)

    def after_delete(self):
        reconcile_deleted_document(self)

    def on_update_after_submit(self):
        reconcile_document_projects(self)
