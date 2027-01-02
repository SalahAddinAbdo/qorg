"""Account-bound request keys for QOrg-managed portal forms (Frappe v16)."""
from __future__ import annotations

from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime

from qorg.qorg.people_and_opportunities.portal_ownership import is_website_user, portal_owned_reference

MANAGED_FORMS = {
    "external-profile-form": "External Person",
    "participation-application": "Participation Application",
    "employment-application": "Job Applicant",
    "supplier-registration": "Supplier Registration",
    "tender-submission": "Procurement Submission",
}


def managed_type(form):
    doctype = MANAGED_FORMS.get(form.route)
    if doctype and form.doc_type != doctype:
        frappe.throw(_("The managed Web Form has an incorrect document type."), frappe.ValidationError)
    return doctype


def owns_reference(doctype, name):
    if doctype == "External Person":
        return frappe.db.get_value(doctype, name, "user") == frappe.session.user
    if doctype == "Supplier Registration":
        return frappe.db.get_value(doctype, name, "owner") == frappe.session.user
    if doctype == "Procurement Submission":
        data = frappe.db.get_value(doctype, name, ["owner", "supplier_registration"], as_dict=True)
        return bool(data and (data.owner == frappe.session.user or (
            data.supplier_registration and frappe.db.get_value(
                "Supplier Registration", data.supplier_registration, "owner"
            ) == frappe.session.user
        )))
    return portal_owned_reference(doctype, name)


def check_request_owner(request, doctype):
    if frappe.session.user == "Guest" or request.owner != frappe.session.user:
        frappe.throw(_("This Web Form Request belongs to another account."), frappe.PermissionError)
    for row in request.get("references") or []:
        if row.link_doctype != doctype or not owns_reference(doctype, row.link_name):
            frappe.throw(_("The referenced record is not owned by the current user."), frappe.PermissionError)


def validate_web_form_request(doc, method=None):
    if not is_website_user() or not doc.web_form:
        return
    doctype = managed_type(frappe.get_doc("Web Form", doc.web_form))
    if not doctype:
        return  # Native and other installed applications' Web Forms are independent.

    old = doc.get_doc_before_save()
    if old:
        # Native accept may append a newly created reference and mark first use.
        # It must not replace the original request identity or seeded values.
        for field in ("owner", "web_form", "key", "web_form_values", "doc_values"):
            if doc.get(field) != old.get(field):
                frappe.throw(_("The Web Form Request identity cannot be changed."), frappe.PermissionError)
        if (doc.expires_on or old.expires_on) and (
            not doc.expires_on or not old.expires_on
            or get_datetime(doc.expires_on) != get_datetime(old.expires_on)
        ):
            frappe.throw(_("The Web Form Request expiry cannot be changed."), frappe.PermissionError)
        previous = {(r.link_doctype, r.link_name) for r in old.get("references") or []}
        current = {(r.link_doctype, r.link_name) for r in doc.get("references") or []}
        if not previous.issubset(current):
            frappe.throw(_("The Web Form Request reference cannot be changed."), frappe.PermissionError)
    check_request_owner(doc, doctype)
    if doc.get("expires_on") and get_datetime(doc.expires_on) <= now_datetime():
        frappe.throw(_("The Web Form Request has expired."), frappe.PermissionError)


class ManagedPortalWebFormMixin:
    def get_context(self, context):
        # Native v16 intentionally rejects key-required routes before rendering.
        # Existing bookmarks and bare portal links must first go through the
        # account-bound request workflow, not be granted unscoped permissions.
        if self.route in {"employment-application", "participation-application"} and not frappe.form_dict.get("web_form_request_key"):
            kind = "employment" if self.route == "employment-application" else "participation"
            prefix = "/api/method/qorg.qorg.people_and_opportunities.web_form_workflow."
            if frappe.session.user == "Guest":
                target = "/" + self.route
                frappe.redirect("/login?redirect-to=" + quote(target, safe=""))
            elif frappe.form_dict.get("name"):
                name = quote(str(frappe.form_dict.get("name")), safe="")
                frappe.redirect(f"{prefix}open_{kind}_application?application={name}")
            elif frappe.form_dict.get("is_new"):
                opportunity = frappe.form_dict.get("qorg_external_opportunity") or frappe.form_dict.get("opportunity")
                if opportunity:
                    frappe.redirect(f"{prefix}start_{kind}_application?opportunity={quote(str(opportunity), safe='')}")
                frappe.redirect("/opportunities")
            else:
                frappe.redirect("/my-applications")
        if (self.route == "external-profile-form" and is_website_user()
                and not frappe.form_dict.get("name") and not frappe.form_dict.get("web_form_request_key")):
            from qorg.qorg.people_and_opportunities.portal_ownership import get_external_person_for_user
            person = get_external_person_for_user()
            if person:
                # Follow the current user link rather than Frappe's owner-only
                # single-record discovery (e.g. imported profiles).
                frappe.redirect("/external-profile-form/" + quote(person.name, safe=""))
        return super().get_context(context)

    def has_web_form_permission(self, doctype, name, ptype="read"):
        if managed_type(self) == doctype and is_website_user():
            if not owns_reference(doctype, name):
                return False
            if not self.apply_document_permissions:
                if ptype == "read":
                    return True
                if ptype == "write":
                    return bool(self.allow_edit)
        return super().has_web_form_permission(doctype, name, ptype)

    def get_web_form_request(self, key, *, docname=None, for_update=False, allow_used=False):
        doctype = managed_type(self)
        if not doctype:
            return super().get_web_form_request(key, docname=docname, for_update=for_update,
                                                allow_used=allow_used)
        if frappe.session.user == "Guest":
            # Allow the native login redirect for a normal page, but never
            # allow an unauthenticated holder of a portal request key.
            if key:
                frappe.throw(_("Please sign in before using this Web Form Request."), frappe.PermissionError)
            return super().get_web_form_request(key, docname=docname, for_update=for_update,
                                                allow_used=allow_used)
        request = super().get_web_form_request(key, docname=docname, for_update=for_update,
                                               allow_used=allow_used)
        if key and not self.key_required and doctype == "Procurement Submission":
            # The tender form intentionally permits ordinary owned records
            # without a key. Native v16 otherwise silently drops optional keys.
            from frappe.website.doctype.web_form_request.web_form_request import get_web_form_request
            request = get_web_form_request(self.name, key, for_update=for_update,
                                           required=True, allow_used=allow_used)
            if docname and not request.has_reference(docname):
                frappe.throw(_("Invalid Web Form Request"), frappe.PermissionError)
        if request:
            if request.owner != frappe.session.user:
                frappe.throw(_("This Web Form Request belongs to another account."), frappe.PermissionError)
            if is_website_user():
                check_request_owner(request, doctype)
        return request

    def validate_submission(self, doc, uploaded_fields=None):
        doctype = managed_type(self)
        if doctype and frappe.session.user == "Guest":
            frappe.throw(_("Please sign in before using this Web Form."), frappe.PermissionError)
        if doctype and is_website_user() and not doc.is_new():
            if not owns_reference(doctype, doc.name):
                frappe.throw(_("You can edit only your own record."), frappe.PermissionError)
            previous = frappe.get_doc(doctype, doc.name)
            if doctype in {"Participation Application", "Job Applicant"}:
                from qorg.qorg.people_and_opportunities.web_form_services import _assert_application_editable
                opportunity_field = "qorg_external_opportunity" if doctype == "Job Applicant" else "opportunity"
                if previous.get(opportunity_field):
                    _assert_application_editable(previous, frappe.get_doc("External Opportunity", previous.get(opportunity_field)))
            # Frappe's native accept copies submitted values even for read-only
            # web form fields. Preserve those fields from authoritative storage.
            for field in self.web_form_fields:
                if field.read_only and doc.meta.has_field(field.fieldname):
                    doc.set(field.fieldname, previous.get(field.fieldname))
        if doctype in {"Participation Application", "Job Applicant"} and is_website_user() and doc.is_new():
            from qorg.qorg.people_and_opportunities.web_form_workflow import assert_public_application
            from qorg.qorg.people_and_opportunities.portal_ownership import assert_owned_external_person
            from qorg.qorg.people_and_opportunities.profile_completeness import validate_profile_for_opportunity
            is_job = doctype == "Job Applicant"
            opportunity_field = "qorg_external_opportunity" if is_job else "opportunity"
            person_field = "qorg_external_person" if is_job else "external_person"
            if not doc.get(opportunity_field):
                frappe.throw(_("Open the application from a published opportunity."))
            from qorg.qorg.doctype.participation_application.participation_application import lock_and_get_opportunity
            opportunity = lock_and_get_opportunity(doc.get(opportunity_field))
            assert_public_application(opportunity, {"Employment"} if is_job else {"Volunteering", "Internship"})
            person = assert_owned_external_person(doc.get(person_field), active_only=True)
            validate_profile_for_opportunity(person, opportunity)
            doc.set(person_field, person.name)
            if is_job:
                if not opportunity.get("job_opening"):
                    frappe.throw(_("The employment opportunity is not linked to a Job Opening."))
                if frappe.db.exists("Job Applicant", {opportunity_field: opportunity.name, person_field: person.name}):
                    frappe.throw(_("You already applied for this opportunity."))
                for field, value in {"job_title": opportunity.get("job_opening"), "applicant_name": person.get("full_name"),
                                     "email_id": person.get("primary_email"), "phone_number": person.get("mobile_no"),
                                     "status": "Open", "source": "Portal"}.items():
                    doc.set(field, value)
        return super().validate_submission(doc, uploaded_fields=uploaded_fields)
