import frappe
from frappe.model.document import Document
from frappe.utils import now_datetime

from qorg.qorg.volunteer_management import services


class ParticipationServiceLog(Document):
    def validate(self):
        services.validate_service_log(self)
        previous = self.get_doc_before_save()
        if self.status == "Verified":
            if not previous or previous.status != "Verified":
                self.verified_by = frappe.session.user
                self.verified_on = now_datetime()
            else:
                self.verified_by = previous.verified_by
                self.verified_on = previous.verified_on
        elif previous and previous.status == "Verified":
            # Keep the original attestation in the rejection audit trail.
            self.verified_by = previous.verified_by
            self.verified_on = previous.verified_on
        else:
            self.verified_by = None
            self.verified_on = None

    def on_update(self):
        services.update_verified_hours(self.engagement)

    def after_delete(self):
        services.update_verified_hours(self.engagement)
