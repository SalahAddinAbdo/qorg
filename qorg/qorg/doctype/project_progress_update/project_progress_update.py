from __future__ import annotations

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

from qorg.qorg.project_management.services.progress_engine import validate_progress_update
from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects, reconcile_deleted_document
from qorg.qorg.project_management.settings import get_project_cycle_settings


class ProjectProgressUpdate(Document):
    def validate(self):
        settings = get_project_cycle_settings()
        previous = self.get_doc_before_save()
        old_status = previous.get("status") if previous else "Draft"
        # This is a non-submittable operational record. Its status, not an
        # optional Workflow state, controls whether results are authoritative.
        if self.status != old_status and (self.status in ("Approved", "Rejected", "Cancelled") or old_status == "Approved"):
            roles = {"System Manager", "Projects Manager"}
            for row in settings.get("project_workflow_role_mappings") or []:
                if row.get("enabled") and row.get("process_doctype") == self.doctype and row.get("approver_role"):
                    roles.add(row.get("approver_role"))
            if frappe.session.user != "Administrator" and not roles.intersection(frappe.get_roles()):
                frappe.throw(_("Only an authorized project approver may approve, reject or reopen a progress update."), frappe.PermissionError)
        if previous and old_status == "Approved" and self.status != "Approved" and not settings.allow_progress_update_correction:
            frappe.throw(_("Approved Progress Update corrections are disabled in Projects Settings."))
        if previous and old_status == "Approved" and settings.lock_approved_progress_updates:
            if self.status == "Approved":
                # No silent replacement of an approved record. Drafting a
                # correction is a separate, permission-checked operation.
                compare = [f.fieldname for f in self.meta.fields if f.fieldtype not in ("Section Break", "Column Break", "Tab Break", "HTML") and f.fieldname not in ("status", "workflow_state", "update_locked")]
                if any(self.has_value_changed(name) for name in compare):
                    frappe.throw(_("Reopen the approved update before changing its contents."))
            elif self.status not in ("Draft", "Cancelled", "Rejected"):
                frappe.throw(_("Reopen the approved update to Draft before review."))
        validate_progress_update(self)
        if self.period_start_date and self.period_end_date and getdate(self.period_end_date) < getdate(self.period_start_date):
            frappe.throw(_("Period End Date cannot be before Period Start Date."))
        if self.period_start_date and self.period_end_date and (
            not self.reporting_period_label or not previous
            or any(self.has_value_changed(field) for field in
                   ("period_start_date", "period_end_date", "custom_period_title"))
        ):
            self.reporting_period_label = self._period_label()
        duplicate = {"project": self.project, "period_start_date": self.period_start_date,
                     "period_end_date": self.period_end_date, "name": ["!=", self.name or ""]}
        duplicates = frappe.get_all(self.doctype, filters=duplicate, fields=["name", "status"])
        if any(row.get("status") not in ("Cancelled", "Rejected") for row in duplicates):
            frappe.throw(_("A Progress Update already exists for this Project and reporting period."))
        if self.status == "Approved" and old_status != "Approved":
            self.approved_on = nowdate()
        self.update_locked = int(self.status == "Approved" and settings.lock_approved_progress_updates)

    def _period_label(self):
        custom = str(self.custom_period_title or "").strip()
        return custom or f"{getdate(self.period_start_date).isoformat()} – {getdate(self.period_end_date).isoformat()}"

    def on_update(self):
        reconcile_document_projects(self)

    def after_delete(self):
        reconcile_deleted_document(self)

    def on_trash(self):
        if self.status == "Approved":
            frappe.throw(_("Reopen or cancel the approved progress update before deleting it."))
