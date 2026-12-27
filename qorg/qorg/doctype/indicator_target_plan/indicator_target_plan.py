from __future__ import annotations
import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt
from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects, reconcile_deleted_document, reconcile_project
class IndicatorTargetPlan(Document):
    def validate(self):
        indicator=frappe.db.get_value("Project Indicator",self.indicator,["project","status","life_of_project_target"],as_dict=True)
        if not indicator or indicator.project != self.project: frappe.throw(_("Indicator must belong to the selected Project."))
        if indicator.status=="Inactive": frappe.throw(_("Inactive Indicators cannot be planned."))
        if self.period_start_date and self.period_end_date and self.period_end_date < self.period_start_date: frappe.throw(_("Period End Date cannot be before Period Start Date."))
        if any(flt(self.get(field)) < 0 for field in ("period_target", "cumulative_target", "numerator_target", "denominator_target")): frappe.throw(_("Target Value cannot be negative."))
        duplicate={"project":self.project,"indicator":self.indicator,"period_start_date":self.period_start_date,"period_end_date":self.period_end_date,"name":["!=",self.name or ""]}
        if frappe.db.exists(self.doctype,duplicate): frappe.throw(_("A Target Plan already exists for this Indicator and period."))

    def on_update(self):
        reconcile_document_projects(self)

    def after_delete(self):
        reconcile_deleted_document(self)

    def on_cancel(self):
        reconcile_document_projects(self)

    def on_update_after_submit(self):
        reconcile_document_projects(self)
