from __future__ import annotations
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, nowdate
from qorg.qorg.project_management.services.common import unique_child_rows
from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects, reconcile_deleted_document, reconcile_project
class ProjectBeneficiaryPlan(Document):
    def validate(self):
        unique_child_rows(self,"beneficiary_breakdown",("governorate","district","beneficiary_type","gender","age_group","disability_status"),"Beneficiary Breakdown")
        rows=self.get("beneficiary_breakdown") or []
        self.planned_individuals_total=sum(flt(r.get("planned_individuals")) for r in rows)
        self.actual_individuals_total=sum(flt(r.get("actual_individuals")) for r in rows)
        self.planned_households_total=sum(flt(r.get("planned_households")) for r in rows)
        self.actual_households_total=sum(flt(r.get("actual_households")) for r in rows)
        self.planned_pwd_total=sum(flt(r.get("planned_pwd")) for r in rows)
        self.actual_pwd_total=sum(flt(r.get("actual_pwd")) for r in rows)
        self.individual_achievement_total=(self.actual_individuals_total/self.planned_individuals_total*100) if self.planned_individuals_total else 0
        self.household_achievement_total=(self.actual_households_total/self.planned_households_total*100) if self.planned_households_total else 0
    def before_submit(self):
        if not self.actuals_finalized:
            frappe.throw(_("Finalize beneficiary actuals before submitting the plan."))
        self.actuals_finalized_on = nowdate()
        self.actuals_finalized_by = frappe.session.user
        self.status = "Actuals Finalized"

    def on_update(self):
        if int(self.docstatus) == 0:
            reconcile_document_projects(self)

    def on_submit(self):
        reconcile_document_projects(self)

    def on_cancel(self):
        self.db_set({"status": "Cancelled", "actuals_finalized": 0})
        reconcile_document_projects(self)

    def after_delete(self):
        reconcile_deleted_document(self)

    def before_update_after_submit(self):
        previous = self.get_doc_before_save()
        if previous and previous.get("actuals_finalized"):
            if any(self.has_value_changed(field) for field in ("status", "actuals_finalized", "actuals_finalized_on", "actuals_finalized_by", "beneficiary_breakdown", "actual_individuals_total", "actual_households_total", "actual_pwd_total")):
                frappe.throw(_("Cancel and amend the finalized beneficiary plan before adjusting its actuals."))

    def on_update_after_submit(self):
        reconcile_document_projects(self)
