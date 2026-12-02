import frappe
from frappe import _
from frappe.model.document import Document
class FeedbackTemplate(Document):
 def validate(self):
  total=sum(row.weight or 0 for row in self.items or [])
  if abs(total-100)>0.001:frappe.throw(_("Feedback weights must equal 100%. Current total: {0}; difference: {1}.").format(total,100-total))
