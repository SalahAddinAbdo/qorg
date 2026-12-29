import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import getdate, now_datetime
from qorg.qorg.workflow.provisioning import has_active_workflow


class WorkCommencementNotice(Document):
    def validate(self):
        self._load_source_context()
        if self.status == "Commenced":
            if not self.actual_commencement_date:
                frappe.throw(_("Actual Commencement Date is required."))
            if not self.supervisor_confirmed_by:
                frappe.throw(_("Supervisor confirmation is required."))
        if self.status in {"Deferred", "No Show"} and not (self.delay_no_show_reason or "").strip():
            frappe.throw(_("Delay / No-show Reason is required."))
        if self.actual_commencement_date and self.expected_joining_date and self.status == "Commenced":
            if getdate(self.actual_commencement_date) < getdate(self.expected_joining_date) and not (self.commencement_remarks or "").strip():
                frappe.throw(_("Commencement Remarks are required when Actual Commencement Date is before Expected Joining Date."))

    def before_submit(self):
        if not has_active_workflow(self.doctype):
            self.status = "Commenced"
        from qorg.qorg.employee_lifecycle.service import prepare_commencement
        prepare_commencement(self)
        self.hr_verified_by = frappe.session.user
        self.hr_verification_date = now_datetime()

    def on_submit(self):
        from qorg.qorg.employee_lifecycle.service import finalize_commencement
        finalize_commencement(self)

    def on_cancel(self):
        if not has_active_workflow(self.doctype):
            self.db_set("status", "Cancelled", update_modified=False)
        # Never delete or roll back Employee/Contract records automatically. They may already
        # have downstream payroll, attendance or onboarding activity.
        if self.job_applicant and frappe.db.exists("Job Applicant", self.job_applicant):
            meta = frappe.get_meta("Job Applicant")
            values = {}
            if meta.has_field("qorg_selection_status"):
                values["qorg_selection_status"] = "Appointment Issued"
            if meta.has_field("qorg_next_action"):
                values["qorg_next_action"] = "Review cancelled commencement and linked lifecycle records"
            if values:
                frappe.db.set_value("Job Applicant", self.job_applicant, values, update_modified=False)

    def _load_source_context(self):
        if not self.appointment_letter:
            return
        appointment = frappe.get_doc("Appointment Letter", self.appointment_letter)
        # HRMS v16 stores the relationship in the native job_offer field.
        # Retain the extension field as a fallback for historical records.
        native_offer = appointment.get("job_offer")
        extended_offer = appointment.get("qorg_job_offer")
        if native_offer and extended_offer and native_offer != extended_offer:
            frappe.throw(_("The Appointment Letter contains conflicting Job Offer links."))
        offer_name = native_offer or extended_offer
        if offer_name:
            if self.job_offer and self.job_offer != offer_name:
                frappe.throw(_("Job Offer must match the linked Appointment Letter."))
            self.job_offer = offer_name
            offer = frappe.get_doc("Job Offer", offer_name)
            if self.job_applicant and self.job_applicant != offer.job_applicant:
                frappe.throw(_("Job Applicant must match the linked Job Offer."))
            if offer.job_applicant:
                self.job_applicant = offer.job_applicant
            if not self.get("designation"):
                self.designation = offer.get("designation")
        company = appointment.get("company")
        if company and self.company and self.company != company:
            frappe.throw(_("Company must match the linked Appointment Letter."))
        if company and not self.company:
            self.company = company
        if not self.expected_joining_date:
            self.expected_joining_date = appointment.get("qorg_expected_joining_date") or appointment.get("appointment_date")
        mapping = {
            "qorg_job_applicant": "job_applicant",
            "qorg_project": "project",
            "qorg_branch": "branch",
            "qorg_cost_center": "cost_center",
            "qorg_expected_joining_date": "expected_joining_date",
        }
        for source, target in mapping.items():
            if not self.get(target) and appointment.meta.has_field(source):
                self.set(target, appointment.get(source))
        if self.employee and frappe.db.exists("Employee", self.employee):
            employee = frappe.get_doc("Employee", self.employee)
            for fieldname in ("company", "designation", "department", "reports_to"):
                if not self.get(fieldname):
                    self.set(fieldname, employee.get(fieldname))
