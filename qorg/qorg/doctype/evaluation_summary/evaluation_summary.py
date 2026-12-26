import frappe
from frappe.model.document import Document
from qorg.qorg.procurement_contracting.evaluation_service import rebuild_summary, populate_summary
class EvaluationSummary(Document):
 def validate(self):
  if self.procurement_process:
   populate_summary(self)
 @frappe.whitelist(methods=["POST"])
 def rebuild(self):
  self.check_permission("write")
  self.reload()
  return rebuild_summary(self.procurement_process)
