import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate


class BudgetActualAccountRule(Document):
    def validate(self):
        account_company = frappe.db.get_value("Account", self.account, "company")
        if account_company and account_company != self.company:
            frappe.throw(_("Account {0} does not belong to Company {1}.").format(self.account, self.company))
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            frappe.throw(_("Effective To cannot precede Effective From."))
        if not self.enabled or not self.parent: return
        rows=frappe.get_all("Budget Actual Account Rule",filters={"parent":self.parent,"parenttype":self.parenttype,"parentfield":self.parentfield,"company":self.company,"account":self.account,"recognition_type":self.recognition_type,"priority":self.priority or 0,"enabled":1},fields=["name","effective_from","effective_to"])
        start=getdate(self.effective_from) if self.effective_from else None;end=getdate(self.effective_to) if self.effective_to else None
        for row in rows:
            if row.name==self.name: continue
            rs=getdate(row.effective_from) if row.effective_from else None;re=getdate(row.effective_to) if row.effective_to else None
            if (not end or not rs or rs<=end) and (not re or not start or start<=re): frappe.throw(_("An enabled account rule with the same scope and priority overlaps this effective period: {0}").format(row.name))
