import frappe
from frappe import _
from frappe.model.document import Document


class BudgetActualAccountRule(Document):
    def validate(self):
        account_company = frappe.db.get_value("Account", self.account, "company")
        if account_company and account_company != self.company:
            frappe.throw(_("Account {0} does not belong to Company {1}.").format(self.account, self.company))
        if self.effective_from and self.effective_to and self.effective_to < self.effective_from:
            frappe.throw(_("Effective To cannot precede Effective From."))
