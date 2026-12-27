"""Shared validation of API and standard workflow evidence, without auto-submitting HRMS documents."""
import frappe
from frappe import _
from frappe.utils import get_datetime
from .fleet_engine import lock_resources, validate_allocation, has_open_maintenance, _unsafe_vehicle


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
    request=frappe.get_doc("Vehicle Request",trip.vehicle_request)
    lock_resources(trip.vehicle,trip.driver)
    if request.docstatus!=1 or (has_active_workflow(request.doctype) and request.workflow_state not in ("Assigned","Trip Created")):
        frappe.throw(_("Trip requires an active assigned Vehicle Request."))
    for field in ("vehicle","driver","company","project","travel_request"):
        if (trip.get(field) or "")!=(request.get(field) or ""):frappe.throw(_("Trip {0} must match the allocated request.").format(field))
    if get_datetime(trip.planned_departure)!=get_datetime(request.required_from) or get_datetime(trip.planned_return)!=get_datetime(request.required_until):
        frappe.throw(_("Trip planned dates must match the approved allocation."))
    if frappe.db.exists("Vehicle Trip",{"vehicle_request":request.name,"name":["!=",trip.name or ""],"docstatus":["<",2]}):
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
    log=frappe.db.get_value("Vehicle Log",trip.vehicle_log,["docstatus","qorg_vehicle_trip","license_plate"],as_dict=True) if trip.vehicle_log else None
    if not log or log.docstatus!=1 or log.qorg_vehicle_trip!=trip.name or log.license_plate!=trip.vehicle:
        frappe.throw(_("Submit the linked Vehicle Log before closing the trip."))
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


def guard_log(doc,method=None):
    trip_name=doc.get("qorg_vehicle_trip")
    if not trip_name:return
    frappe.db.get_value("Vehicle Trip",trip_name,"name",for_update=True)
    trip=frappe.get_doc("Vehicle Trip",trip_name)
    if trip.docstatus!=1 or trip.trip_status!="Returned" or trip.vehicle!=doc.license_plate or trip.driver!=doc.employee:
        frappe.throw(_("Vehicle Log must match a submitted returned trip."))
    if trip.vehicle_log and trip.vehicle_log!=doc.name and frappe.db.get_value("Vehicle Log",trip.vehicle_log,"docstatus") in (0,1):frappe.throw(_("Trip already has a linked Vehicle Log."))
    if frappe.db.exists("Vehicle Log",{"qorg_vehicle_trip":trip_name,"name":["!=",doc.name or ""],"docstatus":["<",2]}):
        frappe.throw(_("An active Vehicle Log already exists for this trip."))
    if int(doc.odometer)!=int(trip.closing_odometer):frappe.throw(_("Log odometer must match trip return."))
    # The only reimbursable fuel in the native log is a single employee-paid row.
    rows=[r for r in trip.fuel_entries or [] if r.payment_method=="Employee Paid"]
    from frappe.utils import flt
    if len(rows)>1:frappe.throw(_("Multiple employee-paid fuel rows require separate accounting review."))
    if rows:
        row=rows[0]
        if row.currency!=frappe.get_cached_value("Company",trip.company,"default_currency") or abs(flt(doc.fuel_qty)-flt(row.quantity))>0.000001 or abs(flt(doc.price)-flt(row.unit_price))>0.000001:
            frappe.throw(_("Vehicle Log fuel must match the employee-paid company-currency fuel row."))
    elif flt(doc.fuel_qty) or flt(doc.price):frappe.throw(_("Do not duplicate company-paid fuel in the employee Vehicle Log."))
    if doc.get("service_detail"):frappe.throw(_("Use independently supported service accounting; trip log does not approve service reimbursement."))


def guard_log_cancel(doc,method=None):
    trip_name=doc.get("qorg_vehicle_trip")
    if not trip_name:return
    frappe.db.get_value("Vehicle Trip",trip_name,"name",for_update=True)
    trip=frappe.get_doc("Vehicle Trip",trip_name)
    if trip.trip_status=="Closed":
        frappe.throw(_("Reopen or reverse the trip through a controlled correction before cancelling its log."))
    if trip.vehicle_log==doc.name:frappe.db.set_value("Vehicle Trip",trip_name,"vehicle_log",None)
