import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import nowdate, now_datetime
class ParticipationCertificate(Document):
    def validate(self):
        if self.engagement:
            e=frappe.get_doc("Participation Engagement",self.engagement)
            e.check_permission("read")
            if e.docstatus!=1 or e.status!="Completed":frappe.throw(_("Certificate can be issued only for a completed engagement."))
            for field in ("external_person","participation_type","role_title","start_date","end_date"):
                if not self.get(field):self.set(field,e.get(field))
            self.hours_completed=e.completed_hours
        if self.status=="Revoked" and not (self.revocation_reason or "").strip():frappe.throw(_("Revocation Reason is required."))


    def on_update(self):
        if self.status == "Issued":
            frappe.db.set_value("Participation Engagement", self.engagement, {"certificate":self.name,"certificate_issued":1,"certificate_date":self.issue_date or nowdate()}, update_modified=False)
        elif self.status == "Revoked" and frappe.db.get_value("Participation Engagement",self.engagement,"certificate")==self.name:
            frappe.db.set_value("Participation Engagement",self.engagement,{"certificate":None,"certificate_issued":0,"certificate_date":None},update_modified=False)
