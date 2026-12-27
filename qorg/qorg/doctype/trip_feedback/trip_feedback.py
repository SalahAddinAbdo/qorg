import frappe
from frappe import _
from frappe.model.document import Document

from qorg.qorg.employee_mobility import feedback


class TripFeedback(Document):
    def before_insert(self):
        feedback.initialize_feedback(self)

    def validate(self):
        trip = feedback.lock_trip(self.vehicle_trip)
        previous = self.get_doc_before_save()
        self.reviewer_user = feedback.assert_reviewer(self, trip, allow_request=self.is_new() and self.docstatus == 0)
        if previous:
            if not previous.feedback_due_date:
                frappe.throw(_("This is a legacy feedback draft. Ask Fleet to remove it and request a fresh evaluation."))
            feedback.assert_snapshot(self, previous)
        # The only exception for another actor is a blank server-issued request.
        if self.reviewer_user != frappe.session.user:
            if any(row.rating or row.comments for row in self.items) or self.general_comments or self.safety_incident:
                frappe.throw(_("A feedback request must not contain an evaluation."), frappe.PermissionError)
        feedback.calculate_scores(self)

    def before_submit(self):
        trip = feedback.lock_trip(self.vehicle_trip)
        feedback.assert_reviewer(self, trip)
        feedback.calculate_scores(self)

    def before_update_after_submit(self):
        feedback.assert_submitted_unchanged(self)

    def before_cancel(self):
        if not feedback.can_manage():
            frappe.throw(_("Only a feedback manager may cancel an evaluation."), frappe.PermissionError)
        frappe.db.get_value("Vehicle Trip", self.vehicle_trip, "name", for_update=True)
        feedback.assert_submitted_unchanged(self)

    def on_trash(self):
        if self.docstatus != 0 or not feedback.can_manage():
            frappe.throw(_("Only a feedback manager may remove draft feedback."), frappe.PermissionError)
        frappe.db.get_value("Vehicle Trip", self.vehicle_trip, "name", for_update=True)
