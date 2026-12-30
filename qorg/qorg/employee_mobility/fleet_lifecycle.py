"""Shared validation of API and standard workflow evidence, without auto-submitting HRMS documents."""
import frappe
from frappe import _
from frappe.utils import add_to_date, flt, get_datetime, getdate
from .fleet_engine import lock_resources, validate_allocation, has_open_maintenance, _unsafe_vehicle, calculate_trip
from .fleet_finance import employee_paid_log_values


def has_active_workflow(doctype):
    from qorg.qorg.workflow.provisioning import has_active_workflow as active
    return active(doctype)


def linked_inspection(trip, kind, required=True):
    field="pretrip_inspection" if kind=="Pre-trip" else "posttrip_inspection"
    name=trip.get(field)
    if not name:
        if required:frappe.throw(_("A submitted {0} inspection is required.").format(kind))
        return None
    row=frappe.db.get_value("Vehicle Inspection",name,["docstatus","result","vehicle","vehicle_trip","inspection_type"],as_dict=True)
    if not row or row.docstatus!=1 or row.vehicle!=trip.vehicle or row.vehicle_trip!=trip.name or row.inspection_type!=kind:
        frappe.throw(_("Inspection must be submitted and match this trip, vehicle and type."))
    if kind=="Pre-trip" and row.result!="Ready":frappe.throw(_("A submitted Ready pre-trip inspection is required."))
    return row


def validate_passengers(doc, capacity):
    rows = doc.passengers or []
    if len(rows) > int(capacity or 0):
        frappe.throw(_("Passenger count exceeds requested capacity."))
    seen = set()
    for row in rows:
        if row.passenger_type == "Employee":
            if not row.employee or row.external_person or not frappe.db.exists("Employee", {"name": row.employee, "status": "Active"}):
                frappe.throw(_("Select one active employee for passenger row {0}.").format(row.idx))
            identity = ("Employee", row.employee)
        elif row.passenger_type == "External Person":
            if row.employee:
                frappe.throw(_("External passenger row {0} cannot reference an employee.").format(row.idx))
            identity = ("External Person", row.external_person) if row.external_person else None
        else:
            frappe.throw(_("Select a valid passenger type in row {0}.").format(row.idx))
        if identity and identity in seen:
            frappe.throw(_("Passenger is duplicated in row {0}.").format(row.idx))
        if identity:
            seen.add(identity)


def validate_departure_window(trip, request, departure):
    earliest = add_to_date(trip.planned_departure, minutes=-max(0, int(request.allocation_buffer or 0)), as_datetime=True)
    if get_datetime(departure) < get_datetime(earliest) or get_datetime(departure) >= get_datetime(trip.planned_return):
        frappe.throw(_("Departure must be within the approved allocation window; cancel and amend the allocation if needed."))


def ensure_request(doc):
    if not doc.vehicle or not doc.driver:frappe.throw(_("Allocate a vehicle and driver before submission."))
    validate_allocation(doc)


def request_transition(doc):
    state=doc.workflow_state if has_active_workflow(doc.doctype) else None
    if state in ("Assigned","Trip Created","Completed"):
        if not doc.vehicle or not doc.driver:frappe.throw(_("Allocate a vehicle and driver first."))
        if state=="Assigned":ensure_request(doc)
        if state in ("Trip Created","Completed"):
            filters={"vehicle_request":doc.name,"docstatus":["<",2]}
            if state=="Completed":filters.update(docstatus=1,trip_status="Closed")
            if not frappe.db.exists("Vehicle Trip",filters):frappe.throw(_("A matching trip is required for this workflow state."))
    old=doc.get_doc_before_save()
    if old and old.docstatus==1 and (old.vehicle!=doc.vehicle or old.driver!=doc.driver):frappe.throw(_("Submitted allocations cannot be reassigned in place; cancel and amend."))


def validate_trip_source(trip):
    request=frappe.get_doc("Vehicle Request",trip.vehicle_request, for_update=True)
    lock_resources(trip.vehicle,trip.driver)
    if request.docstatus!=1 or (has_active_workflow(request.doctype) and request.workflow_state not in ("Assigned","Trip Created")):
        frappe.throw(_("Trip requires an active assigned Vehicle Request."))
    for field in ("vehicle","driver","company","project","travel_request"):
        if (trip.get(field) or "")!=(request.get(field) or ""):frappe.throw(_("Trip {0} must match the allocated request.").format(field))
    if get_datetime(trip.planned_departure)!=get_datetime(request.required_from) or get_datetime(trip.planned_return)!=get_datetime(request.required_until):
        frappe.throw(_("Trip planned dates must match the approved allocation."))
    if frappe.db.get_value("Vehicle Trip",{"vehicle_request":request.name,"name":["!=",trip.name or ""],"docstatus":["<",2]},"name",for_update=True):
        frappe.throw(_("An active trip already exists for this request."))
    return request


def check_ready(trip):
    request=validate_trip_source(trip)
    validate_allocation(request)
    settings=frappe.get_single("Fleet Settings")
    linked_inspection(trip,"Pre-trip",required=bool(settings.inspection_required))
    if _unsafe_vehicle(trip.vehicle) or has_open_maintenance(frappe.db.get_value("Vehicle",trip.vehicle,"qorg_asset")):
        frappe.throw(_("Vehicle is not cleared for release."))
    return request


def check_closed(trip):
    if not trip.actual_departure or not trip.actual_return or trip.trip_status not in ("Returned","Closed"):
        frappe.throw(_("Record departure and return before closing the trip."))
    linked_inspection(trip,"Post-trip",required=bool(frappe.db.get_single_value("Fleet Settings","inspection_required")))
    log=frappe.db.get_value("Vehicle Log",trip.vehicle_log,["docstatus","qorg_vehicle_trip","license_plate","employee","date","last_odometer","odometer","fuel_qty","price","supplier","invoice"],as_dict=True) if trip.vehicle_log else None
    if not log or log.docstatus!=1 or log.qorg_vehicle_trip!=trip.name or log.license_plate!=trip.vehicle:
        frappe.throw(_("Submit the linked Vehicle Log before closing the trip."))
    check_log_readings(trip, log)
    calculate_trip(trip)
    check_log_fuel(trip, log)
    if any(row.action_required and not row.task for row in trip.incidents or []):
        frappe.throw(_("Create follow-up Tasks for incidents requiring action before closing."))


def trip_transition(doc):
    if not has_active_workflow(doc.doctype):
        return
    state=doc.workflow_state
    old=doc.get_doc_before_save()
    if old and old.workflow_state==state:
        return
    if state=="Ready":
        check_ready(doc);doc.trip_status="Ready"
    elif state=="In Progress":
        if not doc.actual_departure or doc.trip_status!="In Progress":frappe.throw(_("Record the trip start using Start Trip first."))
    elif state in ("Returned","Post-trip Check"):
        if not doc.actual_return or doc.trip_status!="Returned":frappe.throw(_("Record the return before proceeding."))
    elif state=="Closed":
        check_closed(doc);doc.trip_status="Closed"


def refresh_request_vehicle(doc,method=None):
    if doc.vehicle:
        from .fleet_api import refresh_vehicle_status
        refresh_vehicle_status(doc.vehicle)


def check_log_readings(trip, log):
    if log.employee != trip.driver or not log.date or getdate(log.date) != getdate(trip.actual_return):
        frappe.throw(_("Vehicle Log driver and date must match the returned trip."))
    if flt(log.last_odometer) != flt(trip.opening_odometer) or flt(log.odometer) != flt(trip.closing_odometer):
        frappe.throw(_("Vehicle Log opening and closing odometers must match the trip."))


def check_log_fuel(trip, log):
    expected = employee_paid_log_values(trip)
    if abs(flt(log.fuel_qty)-flt(expected["fuel_qty"])) > 0.000001 or abs(flt(log.price)-flt(expected["price"])) > 0.000001:
        frappe.throw(_("Vehicle Log fuel must match the employee-paid company-currency reimbursement; do not duplicate company-paid fuel."))
    if expected["fuel_qty"] and any((log.get(field) or "") != (expected[field] or "") for field in ("supplier", "invoice")):
        frappe.throw(_("Vehicle Log supplier and invoice must match the employee-paid fuel evidence."))


def _active_trip(vehicle):
    return frappe.db.exists("Vehicle Trip", {"vehicle": vehicle, "docstatus": 1,
        "trip_status": ["in", ["In Progress", "Returned"]]})


def guard_log(doc,method=None):
    trip_name=doc.get("qorg_vehicle_trip")
    if not trip_name:
        if method == "before_submit" and doc.license_plate:
            lock_resources(doc.license_plate)
            if _active_trip(doc.license_plate):
                frappe.throw(_("Use the linked Vehicle Log for the active vehicle trip."))
        return
    frappe.db.get_value("Vehicle Trip",trip_name,"name",for_update=True)
    trip=frappe.get_doc("Vehicle Trip",trip_name)
    if trip.docstatus!=1 or trip.trip_status!="Returned" or trip.vehicle!=doc.license_plate or trip.driver!=doc.employee:
        frappe.throw(_("Vehicle Log must match a submitted returned trip."))
    if trip.vehicle_log and trip.vehicle_log!=doc.name and frappe.db.get_value("Vehicle Log",trip.vehicle_log,"docstatus") in (0,1):frappe.throw(_("Trip already has a linked Vehicle Log."))
    if frappe.db.exists("Vehicle Log",{"qorg_vehicle_trip":trip_name,"name":["!=",doc.name or ""],"docstatus":["<",2]}):
        frappe.throw(_("An active Vehicle Log already exists for this trip."))
    check_log_readings(trip, doc)
    if method == "before_submit":
        lock_resources(trip.vehicle)
        if flt(frappe.db.get_value("Vehicle", trip.vehicle, "last_odometer")) != flt(trip.opening_odometer):
            frappe.throw(_("Vehicle odometer changed since departure; resolve the discrepancy before submitting the log."))
    check_log_fuel(trip, doc)
    if doc.get("service_detail"):frappe.throw(_("Use independently supported service accounting; trip log does not approve service reimbursement."))


def register_log(doc, method=None):
    if doc.get("qorg_vehicle_trip"):
        frappe.db.set_value("Vehicle Trip", doc.qorg_vehicle_trip, "vehicle_log", doc.name)


def _later_log(doc, linked_only=False):
    filters = {"license_plate": doc.license_plate, "docstatus": 1, "name": ["!=", doc.name]}
    if linked_only:
        filters["qorg_vehicle_trip"] = ["is", "set"]
    return (frappe.db.exists("Vehicle Log", {**filters, "date": [">", doc.date]})
        or frappe.db.exists("Vehicle Log", {**filters, "date": doc.date, "creation": [">", doc.creation]}))


def guard_log_cancel(doc,method=None):
    trip_name=doc.get("qorg_vehicle_trip")
    if not trip_name:
        if method == "before_cancel" and doc.license_plate:
            lock_resources(doc.license_plate)
            if _active_trip(doc.license_plate) or _later_log(doc, linked_only=True):
                frappe.throw(_("Resolve later or active managed trips before cancelling this Vehicle Log."))
        return
    frappe.db.get_value("Vehicle Trip",trip_name,"name",for_update=True)
    trip=frappe.get_doc("Vehicle Trip",trip_name)
    if trip.trip_status=="Closed":
        frappe.throw(_("Reopen or reverse the trip through a controlled correction before cancelling its log."))
    if method == "before_cancel":
        lock_resources(trip.vehicle)
        if (flt(frappe.db.get_value("Vehicle", trip.vehicle, "last_odometer")) != flt(doc.odometer)
            or _later_log(doc)
            or frappe.db.exists("Vehicle Trip", {"vehicle": trip.vehicle, "name": ["!=", trip.name],
                "docstatus": 1, "actual_departure": [">", trip.actual_return]})):
            frappe.throw(_("Later mileage or trips exist; resolve odometer history before cancelling the log."))
    if trip.vehicle_log==doc.name:frappe.db.set_value("Vehicle Trip",trip_name,"vehicle_log",None)
