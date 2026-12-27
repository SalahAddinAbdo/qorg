from frappe.model.document import Document
from qorg.qorg.procurement_contracting.contract_engine import (
    validate_framework_call_off, refresh_framework_consumption, lock_framework,
)


class FrameworkCallOff(Document):
    def validate(self):
        validate_framework_call_off(self)
        if self.docstatus == 0:
            self.status = "Draft"

    def before_submit(self):
        self.status = "Validated"

    def on_submit(self):
        refresh_framework_consumption(self)

    def before_cancel(self):
        lock_framework(self.framework_agreement)
        self.status = "Cancelled"

    def on_cancel(self):
        refresh_framework_consumption(self)
