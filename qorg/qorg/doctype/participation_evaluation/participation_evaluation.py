import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import flt

class ParticipationEvaluation(Document):
    def validate(self):
        engagement = frappe.get_doc("Participation Engagement", self.engagement)
        engagement.check_permission("read")
        if engagement.docstatus != 1 or engagement.status != "Active":
            frappe.throw(_("Evaluation requires an active submitted engagement."))
        values=[flt(self.performance_rating),flt(self.attendance_rating),flt(self.learning_rating)]
        self.overall_rating=flt(sum(values)/len(values),2)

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
