"""Passenger identity, immutable questionnaire and native five-star scoring."""
from contextlib import contextmanager
from math import isfinite

import frappe
from frappe import _
from frappe.utils import flt, add_days, nowdate, getdate, get_datetime


MANAGEMENT_ROLES = {"Fleet Manager", "HR Manager", "System Manager"}
REQUEST_ROLES = MANAGEMENT_ROLES | {"Fleet User"}
CATEGORIES = {"Driver", "Vehicle", "Service"}


def can_manage(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(MANAGEMENT_ROLES.intersection(frappe.get_roles(user)))


def can_request(user=None):
    user = user or frappe.session.user
    return user == "Administrator" or bool(REQUEST_ROLES.intersection(frappe.get_roles(user)))


def eligible_employees(trip):
    if not trip.get("passengers_confirmed"):
        return set()
    return {
        row.employee for row in (trip.get("passengers") or [])
        if row.get("passenger_type") == "Employee" and row.get("attended_trip")
        and row.employee and row.employee != trip.driver
    }


def account_for(employee):
    user = frappe.db.get_value("Employee", {"name": employee, "status": "Active"}, "user_id")
    if not user or user == "Guest" or not frappe.db.get_value("User", user, "enabled"):
        return None
    return user


def lock_trip(name):
    if not name or not frappe.db.get_value("Vehicle Trip", name, "name", for_update=True):
        frappe.throw(_("Select an existing Vehicle Trip."))
    trip = frappe.get_doc("Vehicle Trip", name)
    if trip.docstatus != 1 or trip.trip_status != "Closed":
        frappe.throw(_("Feedback requires a submitted, closed Vehicle Trip."))
    if not trip.get("passengers_confirmed"):
        frappe.throw(_("Confirm actual passengers before requesting feedback."))
    return trip


def criteria(rows):
    return [(r.category, (r.criterion or "").strip(), flt(r.weight)) for r in rows or []]


def validate_criteria(rows):
    values = criteria(rows)
    if not values or any(c not in CATEGORIES or not label or not isfinite(w) or w < 0 or w > 100 for c, label, w in values):
        frappe.throw(_("Feedback requires valid categories, criteria and weights between 0 and 100."))
    if len({(c, label.casefold()) for c, label, _ in values}) != len(values):
        frappe.throw(_("Feedback criteria cannot be duplicated within a category."))
    total = sum(w for _, _, w in values)
    if abs(total - 100) > 0.001:
        frappe.throw(_("Feedback weights must equal 100%. Current total: {0}.").format(total))
    if not any(c == "Driver" and w > 0 for c, _, w in values):
        frappe.throw(_("Include at least one positively weighted Driver criterion."))
    return values


def matching_template(trip):
    vehicle_type = frappe.db.get_value("Vehicle", trip.vehicle, "qorg_vehicle_type")
    names = frappe.get_all("Feedback Template", filters={"active": 1, "vehicle_type": vehicle_type}, pluck="name") if vehicle_type else []
    if not names:
        names = frappe.get_all("Feedback Template", filters={"active": 1, "vehicle_type": ["is", "not set"]}, pluck="name")
    if len(names) != 1:
        frappe.throw(_("Configure exactly one active matching Feedback Template."))
    template = frappe.get_doc("Feedback Template", names[0])
    validate_criteria(template.items)
    return template


def _provisioning(doc):
    return getattr(frappe.flags, "qorg_feedback_request", None) == (doc.vehicle_trip, doc.reviewer, frappe.session.user) and can_request()


@contextmanager
def feedback_request(trip, reviewer):
    # Request-local server flag, not a client-supplied document field.
    previous = getattr(frappe.flags, "qorg_feedback_request", None)
    frappe.flags.qorg_feedback_request = (trip, reviewer, frappe.session.user)
    try:
        yield
    finally:
        frappe.flags.qorg_feedback_request = previous


def assert_reviewer(doc, trip, *, allow_request=False):
    if doc.reviewer not in eligible_employees(trip):
        frappe.throw(_("Only confirmed employee passengers, other than the driver, can evaluate this trip."), frappe.PermissionError)
    user = account_for(doc.reviewer)
    if not user:
        frappe.throw(_("The passenger has no enabled employee user account."), frappe.PermissionError)
    if sum(account_for(employee) == user for employee in eligible_employees(trip)) != 1:
        frappe.throw(_("A user account must identify exactly one confirmed passenger on this trip."), frappe.PermissionError)
    if user != frappe.session.user and not (allow_request and _provisioning(doc)):
        frappe.throw(_("Only the passenger's own user can enter or submit their evaluation."), frappe.PermissionError)
    if doc.get("reviewer_user") and doc.reviewer_user != user:
        frappe.throw(_("Passenger account changed; request a new evaluation."), frappe.PermissionError)
    return user


def initialize_feedback(doc):
    trip = lock_trip(doc.vehicle_trip)
    from .settings import require_fleet_enabled
    require_fleet_enabled(trip.company)
    if not doc.reviewer:
        matches = [employee for employee in eligible_employees(trip) if account_for(employee) == frappe.session.user]
        if len(matches) != 1:
            frappe.throw(_("Your user must identify exactly one confirmed passenger."), frappe.PermissionError)
        doc.reviewer = matches[0]
    user = assert_reviewer(doc, trip, allow_request=True)
    if frappe.db.get_value("Trip Feedback", {"vehicle_trip": trip.name, "reviewer": doc.reviewer,
                       "docstatus": ["<", 2]}, "name", for_update=True):
        frappe.throw(_("Feedback already exists for this passenger and trip."))
    if frappe.db.get_value("Trip Feedback", {"vehicle_trip": trip.name, "reviewer_user": user, "docstatus": ["<", 2]}, "name", for_update=True):
        frappe.throw(_("This user already has feedback for the trip."))
    template = matching_template(trip)
    doc.vehicle, doc.driver, doc.reviewer_user = trip.vehicle, trip.driver, user
    doc.feedback_template = template.name
    doc.feedback_date = nowdate()
    due_days = max(0, int(frappe.db.get_single_value("Fleet Settings", "feedback_due_days") or 0))
    doc.feedback_due_date = add_days(doc.feedback_date, due_days)
    doc.confidential = 1
    doc.follow_up_resolution = doc.follow_up_resolved_by = doc.follow_up_resolved_on = None
    doc.safety_incident = 0
    doc.general_comments = None
    doc.set("items", [])
    for category, criterion, weight in criteria(template.items):
        doc.append("items", {"category": category, "criterion": criterion, "weight": weight})
    # Distinguish server-created requests from a completed review and route
    # workflow responsibility to the actual passenger, not the creator.
    doc.custom_current_responsible_user = user
    doc.flags.qorg_allow_initial_responsible_user = True


def calculate_scores(doc):
    values = validate_criteria(doc.items)
    weighted = driver_weighted = driver_weight = 0.0
    complete = True
    for row, (category, criterion, weight) in zip(doc.items, values):
        fraction = flt(row.rating)
        if not isfinite(fraction) or fraction < 0 or fraction > 1 or abs(fraction * 10 - round(fraction * 10)) > 1e-6:
            frappe.throw(_("Rating must be selected using the five-star field in row {0}.").format(row.idx))
        if not fraction:
            complete = False
        # Frappe Desk Rating stores a fraction (0..1), including half stars.
        row.weighted_score = fraction * 5 * weight / 100
        weighted += row.weighted_score
        if category == "Driver":
            driver_weight += weight
            driver_weighted += fraction * 5 * weight
    if not complete:
        if doc.docstatus == 1:
            frappe.throw(_("Complete every feedback rating before submission."))
        doc.overall_rating = doc.driver_rating = 0
        doc.follow_up_required = 0
        doc.follow_up_status = "Not Required"
        return
    doc.overall_rating = weighted
    doc.driver_rating = driver_weighted / driver_weight
    value = frappe.db.get_single_value("Fleet Settings", "rating_threshold")
    threshold = 3 if value is None else flt(value)
    doc.follow_up_required = int(bool(doc.safety_incident or min(doc.driver_rating, doc.overall_rating) < threshold))
    doc.follow_up_status = "Open" if doc.follow_up_required else "Not Required"
    doc.follow_up_resolution = doc.follow_up_resolved_by = doc.follow_up_resolved_on = None


def _same_field(doc, previous, field, normalize=None):
    left, right = doc.get(field), previous.get(field)
    if not normalize:
        return left == right
    # Desk submits ISO strings while MariaDB returns date/datetime objects.
    # Do not call getdate(None): Frappe would use today for an empty value.
    return (normalize(left) if left not in (None, "") else None) == (
        normalize(right) if right not in (None, "") else None)


def assert_snapshot(doc, previous):
    frozen = ("vehicle_trip", "reviewer", "reviewer_user", "driver", "vehicle", "feedback_template")
    dates = ("feedback_date", "feedback_due_date")
    changed = [field for field in frozen if not _same_field(doc, previous, field)]
    changed.extend(field for field in dates if not _same_field(doc, previous, field, getdate))
    if criteria(doc.items) != criteria(previous.items):
        changed.append("items")
    if changed:
        labels = [_(doc.meta.get_label(field)) if getattr(doc, "meta", None) else field for field in changed]
        frappe.throw(_("Trip, passenger and questionnaire are fixed when feedback is requested. Changed fields: {0}.").format(", ".join(labels)))


def assert_submitted_unchanged(doc):
    previous = doc.get_doc_before_save()
    if not previous:
        frappe.throw(_("Cannot verify the submitted feedback snapshot."))
    assert_snapshot(doc, previous)
    fields = ("safety_incident", "confidential", "general_comments", "overall_rating", "driver_rating", "follow_up_required", "follow_up_status", "follow_up_resolution", "follow_up_resolved_by")
    if (any(not _same_field(doc, previous, field) for field in fields)
        or not _same_field(doc, previous, "follow_up_resolved_on", get_datetime)):
        frappe.throw(_("Submitted passenger evaluations cannot be changed."))
    for row, old in zip(doc.items, previous.items):
        if any(row.get(field) != old.get(field) for field in ("rating", "comments", "weighted_score")):
            frappe.throw(_("Submitted passenger evaluations cannot be changed."))


@frappe.whitelist()
def eligible_trip_query(doctype, txt, searchfield, start, page_len, filters=None, **kwargs):
    """Search only names of the active user's confirmed passenger trips.

    This does not grant read access to a trip's passenger/contact details.
    No caller-selected employee or search field is used.
    """
    user = frappe.session.user
    if not user or user == "Guest":
        return []
    return frappe.db.sql("""select distinct t.name, t.actual_return
        from `tabVehicle Trip` t
        inner join `tabVehicle Passenger` p on p.parent=t.name
            and p.parenttype='Vehicle Trip' and p.parentfield='passengers'
        inner join `tabEmployee` e on e.name=p.employee
        inner join `tabUser` u on u.name=e.user_id and u.enabled=1
        where t.docstatus=1 and t.trip_status='Closed' and t.passengers_confirmed=1
          and p.passenger_type='Employee' and p.attended_trip=1 and p.employee!=t.driver
          and e.status='Active' and e.user_id=%s and t.name like %s
          and not exists (select 1 from `tabTrip Feedback` f
            where f.vehicle_trip=t.name and (f.reviewer=p.employee or f.reviewer_user=e.user_id) and f.docstatus<2)
        order by t.actual_return desc,t.name
        limit %s offset %s""", (user, "%" + (txt or "") + "%", min(50, max(1, int(page_len or 20))), max(0, int(start or 0))))
