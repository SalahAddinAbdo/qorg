from __future__ import annotations
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import date_diff, flt, nowdate
from qorg.qorg.project_management.services.change_control import apply_change_request, validate_change_items
from qorg.qorg.project_management.settings import get_project_cycle_settings
from qorg.qorg.project_management.services.common import validate_dates, validate_team_employee, unique_child_rows
from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects, reconcile_deleted_document, reconcile_project
class ProjectChangeRequest(Document):
    def before_insert(self):
        self.request_date=self.request_date or nowdate()
    def before_validate(self):
        if self.is_new():
            # Use the native naming series rather than demanding user input
            # into a mandatory read-only Code field.
            self.change_request_code = self.name
            self.request_date = self.request_date or nowdate()
        if not self.requested_by and self.project:
            company = frappe.db.get_value("Project", self.project, "company")
            employee = frappe.db.get_value("Employee", {
                "user_id": frappe.session.user, "company": company, "status": "Active",
            }, "name")
            if employee and frappe.db.exists("Project Core Team Assignment", {
                "parent": self.project, "parenttype": "Project", "parentfield": "custom_project_core_team",
                "employee": employee, "active": 1,
            }):
                self.requested_by = employee
        if self.requested_by and (self.is_new() or self.has_value_changed("requested_by") or not self.requesting_department):
            self.requesting_department = frappe.db.get_value("Employee", self.requested_by, "department")
            if not self.requesting_department:
                frappe.throw(_("Assign a Department to the requesting Employee before saving the Change Request."))

    def validate(self):
        validate_dates(self.current_project_end_date,self.proposed_project_end_date,"Current Project End Date","Proposed Project End Date")
        if self.current_project_end_date and self.proposed_project_end_date: self.schedule_change_days=date_diff(self.proposed_project_end_date,self.current_project_end_date)
        self.budget_change_amount=flt(self.proposed_project_budget)-flt(self.current_project_budget)
        self.budget_change_percentage=(self.budget_change_amount/flt(self.current_project_budget)*100) if flt(self.current_project_budget) else 0
        validate_team_employee(self.project,self.requested_by,"Requested By")
        if self.implementation_responsible: validate_team_employee(self.project,self.implementation_responsible,"Implementation Responsible")
        unique_child_rows(self,"affected_items",("reference_doctype","reference_document","field_name"),"Affected Item")
        validate_change_items(self)
        if int(self.docstatus) == 0 and self.change_applied:
            frappe.throw(_("Implementation can only be recorded after native submission."))

    def before_submit(self):
        settings = get_project_cycle_settings()
        if self.status in ("Rejected", "Cancelled"):
            frappe.throw(_("Reopen the rejected request before submitting it."))
        if (self.donor_approval_required or (settings.require_donor_approval_for_budget_changes and self.budget_change_amount)) and self.donor_approval_status not in ("Approved", "Approved with Conditions"):
            frappe.throw(_("Donor approval is required before submitting this Change Request."))
        from qorg.qorg.finance_budget_grants.budget_transfers import is_budget_transfer, require_donor_authorization
        if is_budget_transfer(self):
            require_donor_authorization(self)
        self.status = "Approved"
        self.approval_date = self.approval_date or nowdate()
        self.change_applied = 0
        self.implementation_status = "Not Started"
        self.actual_implementation_date = None
        validate_change_items(self, capture=True)

    def on_update(self):
        if int(self.docstatus) == 0:
            reconcile_document_projects(self)

    def on_submit(self):
        settings = get_project_cycle_settings()
        rows = self.get("affected_items") or []
        from qorg.qorg.finance_budget_grants.budget_transfers import is_budget_transfer
        if not is_budget_transfer(self) and settings.enable_automatic_change_application and rows and all(row.get("field_name") for row in rows):
            apply_change_request(self)
        reconcile_document_projects(self)

    def before_update_after_submit(self):
        previous = self.get_doc_before_save()
        if not previous:
            return
        fields = ("status", "change_applied", "implementation_status", "actual_implementation_date")
        if any(self.has_value_changed(field) for field in fields):
            frappe.throw(_("Use the implementation confirmation action to record execution."))
        # Financial intent remains immutable after approval, even when a site
        # has customized allow-on-submit properties.
        transfer_fields = ("budget_transfer_required", "funding_agreement", "budget_transfer_amount", "donor_approval_required")
        if any(previous.get(field) != self.get(field) for field in transfer_fields):
            frappe.throw(_("Approved budget transfer details cannot be changed after submission."))
        row_fields = ("source_budget_line", "target_budget_line", "budget_period", "transfer_amount")
        old_transfers = [tuple(row.get(field) for field in row_fields) for row in previous.get("budget_transfer_rows") or []]
        new_transfers = [tuple(row.get(field) for field in row_fields) for row in self.get("budget_transfer_rows") or []]
        if old_transfers != new_transfers:
            frappe.throw(_("Approved budget transfer rows cannot be changed after submission."))
        immutable = ("reference_doctype", "reference_document", "field_name", "current_approved_value", "proposed_value", "implementation_status")
        old_rows = {row.name: row for row in previous.get("affected_items") or []}
        rows = self.get("affected_items") or []
        if len(rows) != len(old_rows) or any(row.name not in old_rows or any(row.get(field) != old_rows[row.name].get(field) for field in immutable) for row in rows):
            frappe.throw(_("Approved affected items cannot be changed after submission."))

    def before_cancel(self):
        if int(self.get("change_applied") or 0):
            frappe.throw(_("An applied Change Request cannot be cancelled. Create a compensating Change Request instead."))

    def on_cancel(self):
        self.db_set("status", "Cancelled")
        reconcile_document_projects(self)

    def after_delete(self):
        reconcile_deleted_document(self)

    def on_update_after_submit(self):
        reconcile_document_projects(self)
