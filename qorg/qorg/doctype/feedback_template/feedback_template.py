from frappe.model.document import Document

from qorg.qorg.employee_mobility.feedback import validate_criteria


class FeedbackTemplate(Document):
    def validate(self):
        validate_criteria(self.items)
