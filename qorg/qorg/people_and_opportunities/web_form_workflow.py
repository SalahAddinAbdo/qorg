from __future__ import annotations

import json
from urllib.parse import quote

import frappe
from frappe import _
from frappe.utils import add_to_date, now_datetime, today

from qorg.qorg.people_and_opportunities.portal import get_public_opportunity
from qorg.qorg.people_and_opportunities.portal_ownership import (
    get_external_person_for_user,
    portal_owned_reference,
)
from qorg.qorg.people_and_opportunities.profile_completeness import validate_profile_for_opportunity


@frappe.whitelist()
def start_participation_application(
    opportunity: str | None = None,
    external_opportunity: str | None = None,
    qorg_external_opportunity: str | None = None,
    route: str | None = None,
):
    if frappe.session.user == "Guest":
        frappe.throw(_("Please sign in before applying."), frappe.PermissionError)
    opportunity_value = (
        opportunity or external_opportunity or qorg_external_opportunity or route
        or frappe.form_dict.get("opportunity")
        or frappe.form_dict.get("external_opportunity")
        or frappe.form_dict.get("qorg_external_opportunity")
        or frappe.form_dict.get("route") or ""
    )
    opportunity_value = str(opportunity_value).strip()
    if not opportunity_value or opportunity_value.lower() in {"none", "null", "undefined"}:
        frappe.throw(_("A valid external opportunity is required to start an application."))
    opportunity_name = opportunity_value
    if not frappe.db.exists("External Opportunity", opportunity_name):
        opportunity_name = frappe.db.get_value("External Opportunity", {"route": opportunity_value}, "name")
    if not opportunity_name:
        frappe.throw(_("The selected external opportunity does not exist."))
    opportunity_doc = frappe.get_doc("External Opportunity", opportunity_name)
    assert_public_application(opportunity_doc, {"Volunteering", "Internship"})
    person = get_external_person_for_user()
    if not person:
        frappe.local.response["type"] = "redirect"
        frappe.local.response["location"] = "/external-profile-form"
        return
    person = get_external_person_for_user(required=True, active_only=True)
    person_names = [person.name]
    validate_profile_for_opportunity(person, opportunity_doc)
    existing = frappe.db.get_value(
        "Participation Application",
        {
            "opportunity": opportunity_doc.name,
            "external_person": ["in", person_names],
            "status": ["!=", "Cancelled"],
        },
        "name",
    ) or frappe.db.get_value(
        "Participation Application",
        {
            "opportunity": opportunity_doc.name,
            "owner": frappe.session.user,
            "status": ["!=", "Cancelled"],
        },
        "name",
    )
    if existing:
        request = _create_web_form_request(values={}, reference_doctype="Participation Application", reference_docname=existing)
        _redirect_to_participation_form(request, existing)
        return
    participation_type = opportunity_doc.get("qorg_participation_type") or opportunity_doc.get("participation_type") or "Volunteer"
    values = {"opportunity": opportunity_doc.name, "external_person": person.name, "participation_type": participation_type, "application_date": today(), "status": "Draft"}
    request = _create_web_form_request(values=values)
    _redirect_to_participation_form(request)


def assert_public_application(opportunity, behaviors):
    """Recheck publication, visibility, portal switch, dates and capacity."""
    public = get_public_opportunity(opportunity.get("route"))
    if public["application_kind"] not in behaviors or not public["is_open"]:
        frappe.throw(_("Applications are closed or unavailable for this route."))


@frappe.whitelist()
def start_employment_application(opportunity: str):
    if frappe.session.user == "Guest":
        frappe.throw(_("Please sign in before applying."), frappe.PermissionError)
    opportunity_doc = frappe.get_doc("External Opportunity", opportunity)
    assert_public_application(opportunity_doc, {"Employment"})
    if not opportunity_doc.get("job_opening"):
        frappe.throw(_("The employment opportunity is not linked to a Job Opening."))
    person = get_external_person_for_user()
    if not person:
        frappe.local.response.update(type="redirect", location="/external-profile-form")
        return
    person = get_external_person_for_user(required=True, active_only=True)
    validate_profile_for_opportunity(person, opportunity_doc)
    existing = frappe.db.get_value("Job Applicant", {
        "qorg_external_opportunity": opportunity_doc.name,
        "qorg_external_person": person.name,
    }, "name")
    values = {} if existing else {
        "qorg_external_opportunity": opportunity_doc.name,
        "qorg_external_person": person.name,
        "job_title": opportunity_doc.get("job_opening"),
        "applicant_name": person.get("full_name"),
        "email_id": person.get("primary_email"),
        "phone_number": person.get("mobile_no"),
        "status": "Open",
        "source": "Portal",
    }
    request = _create_web_form_request(
        values, "Job Applicant" if existing else None, existing,
        route="employment-application",
    )
    _redirect_to_participation_form(request, existing, route="employment-application")


def redirect_to_my_participation_applications():
    """Open Frappe's standard Web Form list for the current user's applications."""
    if frappe.session.user == "Guest":
        frappe.local.flags.redirect_location = "/login?redirect-to=/my-applications"
        raise frappe.Redirect

    person = get_external_person_for_user()
    filters = []
    if person:
        filters.append(
            ["Participation Application", "external_person", "=", person.name]
        )
    filters.append(
        ["Participation Application", "owner", "=", frappe.session.user]
    )

    application_names = frappe.get_all(
        "Participation Application",
        or_filters=filters,
        pluck="name",
        order_by="modified desc",
    )

    request = _create_web_form_request(values={})
    for application_name in dict.fromkeys(application_names):
        request.append(
            "references",
            {
                "link_doctype": "Participation Application",
                "link_name": application_name,
            },
        )

    # _create_web_form_request commits the initial insert. Save appended references
    # and commit again because this page is opened through an HTTP GET request.
    request.save(ignore_permissions=True)
    frappe.db.commit()

    key = request.get("key") or request.name
    frappe.local.flags.redirect_location = (
        f"/participation-application/list?web_form_request_key={quote(key, safe='')}"
    )
    raise frappe.Redirect


def _create_web_form_request(
    values: dict,
    reference_doctype: str | None = None,
    reference_docname: str | None = None,
    *, route: str = "participation-application",
):
    web_form = frappe.db.get_value(
        "Web Form", {"route": route, "published": 1}, "name"
    )
    if not web_form:
        frappe.throw(_("Application Web Form is not published."))
    form = frappe.get_doc("Web Form", web_form)
    expected = "Job Applicant" if route == "employment-application" else "Participation Application"
    if form.doc_type != expected or not form.key_required or not form.login_required:
        frappe.throw(_("Application Web Form security settings are not configured correctly."))
    form_fields = {row.fieldname for row in form.web_form_fields}

    request = frappe.new_doc("Web Form Request")
    request.web_form = web_form
    request.web_form_values = json.dumps({k: v for k, v in (values or {}).items() if k in form_fields})
    request.doc_values = json.dumps(values or {})

    if reference_doctype and reference_docname:
        request.append(
            "references",
            {
                "link_doctype": reference_doctype,
                "link_name": reference_docname,
            },
        )

    if request.meta.has_field("expires_on"):
        request.expires_on = add_to_date(now_datetime(), hours=2)

    request.insert(ignore_permissions=True)

    # This whitelisted workflow is opened through a portal link (HTTP GET).
    # Persist the request before redirecting to the Web Form.
    frappe.db.commit()
    return request


def _redirect_to_participation_form(request, docname: str | None = None, *, route="participation-application"):
    key = request.get("key") or request.name
    path = f"/{route}"
    path += f"/{quote(docname, safe='')}" if docname else "/new"

    frappe.local.response["type"] = "redirect"
    frappe.local.response["location"] = f"{path}?web_form_request_key={quote(key, safe='')}"


@frappe.whitelist()
def open_participation_application(application: str | None = None):
    """Open an existing application through the protected standard Web Form route."""
    if frappe.session.user == "Guest":
        frappe.throw(_("Please sign in to open your application."), frappe.PermissionError)

    application_name = (
        application
        or frappe.form_dict.get("application")
        or frappe.form_dict.get("name")
        or ""
    ).strip()
    if not application_name or not frappe.db.exists("Participation Application", application_name):
        frappe.throw(_("The selected application does not exist."))

    application_doc = frappe.get_doc("Participation Application", application_name)
    permitted = portal_owned_reference("Participation Application", application_doc.name)
    if not permitted:
        frappe.throw(_("You are not permitted to open this application."), frappe.PermissionError)

    request = _create_web_form_request(
        values={},
        reference_doctype="Participation Application",
        reference_docname=application_doc.name,
    )
    _redirect_to_participation_form(request, application_doc.name)


@frappe.whitelist()
def open_employment_application(application: str):
    """Issue an account-bound key for an existing portal employment application."""
    if frappe.session.user == "Guest" or not portal_owned_reference("Job Applicant", application):
        frappe.throw(_("You are not permitted to open this application."), frappe.PermissionError)
    if not frappe.db.get_value("Job Applicant", application, "qorg_external_opportunity"):
        frappe.throw(_("This application is not linked to an external opportunity."), frappe.PermissionError)
    request = _create_web_form_request({}, "Job Applicant", application, route="employment-application")
    _redirect_to_participation_form(request, application, route="employment-application")
