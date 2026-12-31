import frappe
from frappe.model.document import Document
from qorg.qorg.procurement_contracting.process_engine import validate_process_setup,freeze_setup,assert_not_frozen,copy_template,freeze_approved_setup
class ProcurementProcess(Document):
 def validate(self):
  from qorg.qorg.procurement_contracting.stage_controls import validate_process_progress
  assert_not_frozen(self); validate_process_setup(self); validate_process_progress(self); freeze_approved_setup(self)
 def before_submit(self):
  from frappe import _
  from qorg.qorg.procurement_contracting.stage_controls import approved_award
  if self.status != "Closed":
   frappe.throw(_("Complete the procurement stages and close the process before submission."))
  approved_award(self.name)
  if not self.setup_frozen: freeze_setup(self)
 @frappe.whitelist()
 def load_technical_template(self): copy_template(self,self.technical_template,"Technical"); self.save(); return True
 @frappe.whitelist()
 def load_financial_template(self): copy_template(self,self.financial_template,"Financial"); self.save(); return True
