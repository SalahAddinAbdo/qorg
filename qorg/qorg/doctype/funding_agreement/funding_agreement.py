import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import cint, flt, getdate, nowdate
from qorg.qorg.finance_budget_grants.currency import append_exchange_audit, prevent_locked_rate_change, validate_agreement_currency
from qorg.qorg.workflow.provisioning import has_active_workflow

class FundingAgreement(Document):
    def validate(self):
        if getdate(self.start_date) > getdate(self.end_date):
            frappe.throw(_("Agreement Start Date cannot be after End Date."))
        if getdate(self.eligibility_start_date) > getdate(self.eligibility_end_date):
            frappe.throw(_("Eligibility Start Date cannot be after End Date."))
        if not 0 <= flt(self.flexibility_percent) <= 100:
            frappe.throw(_("Budget Flexibility must be between 0 and 100%."))
        prevent_locked_rate_change(self)
        result = validate_agreement_currency(self)
        append_exchange_audit(self, result)
        total = sum(flt(row.amount) for row in self.installments)
        if total > flt(self.agreement_amount):
            frappe.throw(_("Funding installments exceed the agreement amount."))
        self._validate_weights()

    def _validate_weights(self):
        weighted = [row for row in self.budget_rules if row.is_active and flt(row.weight_percent)]
        if weighted:
            total = sum(flt(row.weight_percent) for row in weighted)
            if abs(total - 100) > 0.0001:
                frappe.throw(_("Budget Rule weights must total exactly 100%. Current total: {0}%. Difference: {1}%.").format(total, 100-total))

    def before_submit(self):
        self.exchange_rate_locked = 1
        self.closeout_completed = 0
        if not has_active_workflow(self.doctype):
            self.status = "Active"

    def before_cancel(self):
        if (
            not has_active_workflow(self.doctype)
            and self.status not in ("Active", "Suspended", "Closing")
        ):
            frappe.throw(_("Only a submitted Funding Agreement can be cancelled."))

    def on_cancel(self):
        if not has_active_workflow(self.doctype):
            self.db_set("status", "Cancelled", update_modified=False)

    def before_update_after_submit(self):
        previous = self.get_doc_before_save()
        if not previous:
            frappe.throw(_("Cannot verify the previous Funding Agreement state."))
        allowed = {
            "Active": {"Active", "Suspended", "Closing"},
            "Suspended": {"Suspended", "Active"},
            "Closing": {"Closing", "Active", "Closed"},
            "Closed": {"Closed"},
        }
        if self.status not in allowed.get(previous.status, set()):
            frappe.throw(_("Invalid submitted Funding Agreement status transition."))
        # The reporting schedule can update existing reporting evidence but must
        # not add/delete obligations after approval.
        before_rows = {row.name: row for row in previous.get("reporting_schedule") or []}
        after_rows = {row.name: row for row in self.get("reporting_schedule") or []}
        if before_rows.keys() != after_rows.keys():
            frappe.throw(_("Reporting obligations cannot be added or removed after submission."))
        fields = ("report_type", "due_date", "responsible_user", "period_start", "period_end")
        for name, row in after_rows.items():
            old = before_rows[name]
            immutable = fields + (("status", "submitted_on", "reference") if previous.status == "Closed" else ())
            if any(row.get(field) != old.get(field) for field in immutable):
                frappe.throw(_("Approved reporting obligations cannot be modified. Amend the agreement instead."))
        if self.status == "Closed" and previous.status != "Closed":
            if flt(self.refundable_balance):
                frappe.throw(_("Clear the refundable donor balance before closing the Funding Agreement."))
            if any(row.status not in ("Submitted", "Accepted") and row.due_date
                   and str(row.due_date) <= nowdate() for row in self.get("reporting_schedule") or []):
                frappe.throw(_("Submit overdue donor reports before closing the Funding Agreement."))
            self.closeout_completed = 1
        elif cint(self.closeout_completed) != cint(previous.closeout_completed):
            frappe.throw(_("Closeout Completed is controlled by the Funding Agreement closeout transition."))
