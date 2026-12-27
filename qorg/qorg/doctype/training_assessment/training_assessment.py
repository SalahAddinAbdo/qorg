import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.employee_lifecycle.training import validate_assessment


class TrainingAssessment(Document):
    def validate(self):
        validate_assessment(self)

    def on_trash(self):
        if self.status != "Draft":
            frappe.throw(_("Keep submitted or cancelled assessment records for audit."))
