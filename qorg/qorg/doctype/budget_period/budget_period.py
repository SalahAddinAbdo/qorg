import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate
class BudgetPeriod(Document):
    def validate(self):
        self.validate_status_transition()
        from qorg.qorg.finance_period_control.period_factory import validate_period
        validate_period(self)
        if getdate(self.from_date) > getdate(self.to_date): frappe.throw("From Date cannot be after To Date")
        overlap=frappe.db.sql("""select name from `tabBudget Period` where company=%s and name!=%s and status in ('Open','Closed') and from_date<=%s and to_date>=%s limit 1""",(self.company,self.name or '',self.to_date,self.from_date))
        if overlap: frappe.throw(f"Budget Period overlaps with {overlap[0][0]}")
        if self.carry_forward_to:
            target=frappe.get_doc("Budget Period",self.carry_forward_to)
            if target.company!=self.company:frappe.throw("Carry Forward To must belong to the same Company")
            if getdate(target.from_date)<=getdate(self.to_date):frappe.throw("Carry Forward To must start after this period")
        if self.is_default:
            frappe.db.sql("update `tabBudget Period` set is_default=0 where company=%s and name!=%s",(self.company,self.name or ''))


    def validate_status_transition(self):
        previous=self.get_doc_before_save()
        old=previous.status if previous else None
        new=self.status
        if old==new:
            return
        if not old:
            if new in ("Draft","Open"):
                return
        elif (old,new) in (("Draft","Open"),("Closed","Archived")):
            return
        elif self.flags.get("qorg_period_transition")== (old,new) and (old,new) in (("Open","Closed"),("Closed","Open")):
            return
        frappe.throw(_("Use the controlled Close Period or Reopen Period action for this status transition."))
