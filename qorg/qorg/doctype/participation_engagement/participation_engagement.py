import frappe
from frappe import _
from frappe.model.document import Document
from qorg.qorg.volunteer_management import services

TRANSITIONS = {"Active": {"Suspended", "Completed", "Terminated", "Withdrawn"}, "Suspended": {"Active", "Terminated", "Withdrawn"}}

class ParticipationEngagement(Document):
    def validate(self):
        if int(self.docstatus) == 0 and self.status not in ("Draft", "Pending Onboarding"):
            frappe.throw(_("Submit the Engagement to activate participation."))
        if int(self.docstatus) == 0:
            services.validate_engagement_source(self)
        services.validate_engagement(self)

    def before_submit(self):
        if self.status not in ("Draft", "Pending Onboarding", "Active"):
            frappe.throw(_("Only an onboarding engagement can be submitted."))
        services.validate_engagement_source(self)
        self.status = "Active"
        services.validate_engagement(self)

    def before_update_after_submit(self):
        frappe.db.get_value("Participation Engagement", self.name, "name", for_update=True)
        old = self.get_doc_before_save()
        if old and self.status != old.status:
            if self.status not in TRANSITIONS.get(old.status, set()):
                frappe.throw(_("Invalid participation status transition."))
            if frappe.session.user != "Administrator" and not {"Volunteer Manager", "Volunteer Coordinator", "System Manager"}.intersection(frappe.get_roles()):
                frappe.throw(_("Volunteer management permission is required."), frappe.PermissionError)
        services.validate_engagement(self)

    def before_cancel(self):
        for dt in ("Participation Service Log", "Participation Evaluation", "Participation Certificate"):
            if frappe.db.exists(dt, {"engagement": self.name}):
                frappe.throw(_("Resolve linked participation records before cancelling the Engagement: {0}").format(dt))

    def on_cancel(self):
        self.db_set("status", "Cancelled")
