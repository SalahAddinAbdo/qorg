import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt, getdate
from qorg.qorg.volunteer_management.services import lock_active_engagement

class ParticipationEvaluation(Document):
    def validate(self):
        engagement = lock_active_engagement(self)
        previous = self.get_doc_before_save()
        if previous and previous.evaluation_type != self.evaluation_type:
            frappe.throw(_("Evaluation Type cannot be changed after saving."))
        if previous and previous.status == "Cancelled" and self.status != "Cancelled":
            frappe.throw(_("Create a new evaluation instead of reopening a cancelled one."))
        if previous and previous.status == "Completed" and self.status not in ("Completed", "Cancelled"):
            frappe.throw(_("Cancel a completed evaluation instead of returning it to draft."))
        if self.evaluation_date and engagement.start_date and getdate(self.evaluation_date) < getdate(engagement.start_date):
            frappe.throw(_("Evaluation Date cannot be before the engagement start."))
        if self.status == "Completed" and not self.recommendation:
            frappe.throw(_("Recommendation is required for a completed evaluation."))
        values = [flt(self.performance_rating), flt(self.attendance_rating), flt(self.learning_rating)]
        if any(value < 0 or value > 100 for value in values):
            frappe.throw(_("Evaluation ratings must be between 0 and 100."))
        self.overall_rating = flt(sum(values) / len(values), 2)

    def on_update(self):
        self._sync()

    def after_delete(self):
        self._sync()

    def _sync(self):
        mapped = {"Midterm": ("latest_midterm_evaluation", "midterm_rating"), "Final": ("latest_final_evaluation", "final_rating")}
        if self.evaluation_type not in mapped:
            return
        field, rating = mapped[self.evaluation_type]
        latest = frappe.get_all("Participation Evaluation", filters={"engagement":self.engagement,"evaluation_type":self.evaluation_type,"status":"Completed"}, fields=["name","overall_rating"], order_by="evaluation_date desc, modified desc",limit_page_length=1)
        frappe.db.set_value("Participation Engagement",self.engagement,{field:latest[0].name if latest else None,rating:latest[0].overall_rating if latest else 0},update_modified=False)
