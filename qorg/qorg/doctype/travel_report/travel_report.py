import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, nowdate

class TravelReport(Document):
    def validate(self):
        request = frappe.get_doc("Travel Request", self.travel_request)
        if request.docstatus != 1 or not request.qorg_returned:
            frappe.throw(_("The Travel Request must be submitted and marked returned."))
        if self.employee != request.employee or self.company != request.company:
            frappe.throw(_("Employee and Company must match the Travel Request."))
        if self.actual_return <= self.actual_departure:
            frappe.throw(_("Actual Return must be after Actual Departure."))
        if getdate(self.report_date) < getdate(self.actual_return):
            frappe.throw(_("Report Date cannot be before Actual Return."))
        for row in self.results or []:
            if row.completion < 0 or row.completion > 100:
                frappe.throw(_("Completion must be between 0 and 100 in row {0}.").format(row.idx))
            if row.status == "Completed" and row.completion != 100:
                row.completion = 100
        self._set_follow_up_status()
        self.refresh_financials()


    def _set_follow_up_status(self):
        open_rows = [row for row in self.results or [] if row.next_action and row.status not in ("Completed", "Cancelled")]
        self.follow_up_status = "Pending" if open_rows else ("Completed" if any(row.next_action for row in self.results or []) else "Not Required")

    def refresh_financials(self, save=False):
        from qorg.qorg.employee_mobility.travel_finance import settlement
        request = frappe.get_doc("Travel Request", self.travel_request)
        self.approved_amount = request.qorg_approved_total
        self.advance_amount = request.qorg_advance_paid
        self.claimed_amount = request.qorg_claimed_total
        self.payable_amount = request.qorg_payable_total
        self.recoverable_amount = request.qorg_recoverable_total
        mapping = {"Not Started":"Not Started", "Employee Recoverable":"Recoverable", "Settled":"Settled"}
        self.settlement_status = mapping.get(request.qorg_settlement_status, "Pending")
        if save and not self.is_new():
            self.db_set({"approved_amount":self.approved_amount,"advance_amount":self.advance_amount,"claimed_amount":self.claimed_amount,
                "payable_amount":self.payable_amount,"recoverable_amount":self.recoverable_amount,"settlement_status":self.settlement_status},update_modified=False)
