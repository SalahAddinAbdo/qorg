from frappe.model.document import Document
from qorg.qorg.procurement_contracting.contract_engine import validate_acceptance
from qorg.qorg.procurement_contracting.acceptance import validate_acceptance_source, before_cancel_acceptance


class ProcureAcceptance(Document):
    def validate(self):
        validate_acceptance(self)
        validate_acceptance_source(self)

    def before_cancel(self):
        before_cancel_acceptance(self)
