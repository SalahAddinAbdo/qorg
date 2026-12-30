from html import unescape

import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, strip_html
from qorg.qorg.employee_mobility.travel_state import can_claim

class TravelReport(Document):
    def validate(self):
        request = self._lock_request()
        request.check_permission("read")
        # Cancelled reports are history, not an active claim on the travel.
        previous = self.get_doc_before_save()
        if previous and previous.travel_request != self.travel_request:
            frappe.throw(_("Not Allowed") + ": " + _("Travel Request"))
        existing = frappe.db.get_value("Travel Report", {"travel_request": request.name,
                "name": ["!=", self.name or ""], "docstatus": ["<", 2]}, "name", for_update=True)
        if existing:
            frappe.throw(_("Active document {0} already exists for this subject and type.").format(existing))
        if not can_claim(request):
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

    def before_submit(self):
        # The action creates an empty draft; require actual user content at Submit.
        if not unescape(strip_html(self.executive_summary or "")).strip():
            frappe.throw(_("{0} is required before submission.").format(_("Executive Summary")))

    def _lock_request(self):
        return frappe.get_doc("Travel Request", self.travel_request, for_update=True)

    def on_update(self):
        request = self._lock_request()
        if self.docstatus < 2 and request.qorg_travel_report != self.name:
            frappe.db.set_value("Travel Request", request.name, "qorg_travel_report", self.name)

    def _release_request(self):
        from qorg.qorg.employee_mobility.travel_workflow import guard_closed_travel_source
        guard_closed_travel_source(self)
        request = self._lock_request()
        if request.qorg_travel_report == self.name:
            frappe.db.set_value("Travel Request", request.name, "qorg_travel_report", None)

    def before_cancel(self):
        self._release_request()

    def before_discard(self):
        self._release_request()

    def on_trash(self):
        # Leave an amended or replacement report's backlink untouched.
        self._release_request()

    def _set_follow_up_status(self):
        open_rows = [row for row in self.results or [] if row.next_action and row.status not in ("Completed", "Cancelled")]
        self.follow_up_status = "Pending" if open_rows else ("Completed" if any(row.next_action for row in self.results or []) else "Not Required")

    def refresh_financials(self, save=False):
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
