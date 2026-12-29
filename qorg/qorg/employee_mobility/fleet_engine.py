from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import add_to_date,get_datetime,getdate,nowdate,flt
from .fleet_finance import fuel_amounts, validate_fuel_references


def lock_resources(vehicle=None, driver=None):
    # All allocation/submission paths lock in the same order.
    if vehicle: frappe.db.get_value("Vehicle",vehicle,"name",for_update=True)
    if driver: frappe.db.get_value("Employee",driver,"name",for_update=True)


def _window(request, settings):
    buffer=max(0,int(settings.allocation_buffer or 0))
    return (add_to_date(request.required_from,minutes=-buffer,as_datetime=True),
            add_to_date(request.required_until,minutes=buffer,as_datetime=True))


def vehicle_candidates(request):
    settings=frappe.get_single("Fleet Settings");start,end=_window(request,settings)
    filters={"qorg_operational_status":["in",["Available","Allocated","In Trip"]]}
    if request.company:filters["company"]=request.company
    if request.branch:filters["qorg_branch"]=request.branch
    if request.vehicle_type:filters["qorg_vehicle_type"]=request.vehicle_type
    rows=frappe.get_all("Vehicle",filters=filters,fields=["name","qorg_capacity","qorg_asset","qorg_vehicle_type","qorg_branch"])
    return [row for row in rows if int(row.qorg_capacity or 0)>=int(request.capacity_required or 1) and not _vehicle_conflict(row.name,start,end,request.name) and not _unsafe_vehicle(row.name) and not has_open_maintenance(row.qorg_asset)]


def driver_candidates(request):
    settings=frappe.get_single("Fleet Settings");start,end=_window(request,settings)
    profiles=frappe.get_all("Driver Profile",filters={"active":1,"company":request.company},fields=["name","employee","branch","license_expiry","training_expiry","fitness_expiry"])
    valid=[]
    until=getdate(request.required_until)
    for row in profiles:
        if request.branch and row.branch and row.branch!=request.branch:continue
        if not frappe.db.exists("Employee",{"name":row.employee,"company":request.company,"status":"Active"}):continue
        if not row.license_expiry or getdate(row.license_expiry)<until:continue
        if settings.require_valid_training and (not row.training_expiry or getdate(row.training_expiry)<until):continue
        if settings.require_valid_fitness and (not row.fitness_expiry or getdate(row.fitness_expiry)<until):continue
        if request.required_class and not _has_class(row.name,request.required_class,request.required_until):continue
        if not _driver_conflict(row.employee,start,end,request.name):valid.append(row)
    if not settings.require_driver_profile and not settings.require_valid_training and not settings.require_valid_fitness and not request.required_class:
        filters = {"company": request.company, "status": "Active"}
        if request.branch:
            filters["branch"] = request.branch
        employees = frappe.get_all("Employee", filters=filters, fields=["name", "branch"])
        if employees:
            # An existing profile (even inactive, expired or assigned to another
            # company) is evidence that must not be bypassed by the optional mode.
            profiled = set(frappe.get_all("Driver Profile", filters={"employee": ["in", [row.name for row in employees]]}, pluck="employee"))
            for row in employees:
                if row.name not in profiled and not _driver_conflict(row.name, start, end, request.name):
                    valid.append(frappe._dict(employee=row.name, name=None, branch=row.branch))
    return valid


def validate_allocation(request):
    settings=frappe.get_single("Fleet Settings");request.allocation_buffer=int(settings.allocation_buffer or 0)
    lock_resources(request.vehicle,request.driver)
    if request.vehicle and request.vehicle not in {x.name for x in vehicle_candidates(request)}:frappe.throw(_("Selected Vehicle is unavailable, unsuitable, under maintenance, unsafe, or conflicts within the allocation buffer."))
    if request.driver and request.driver not in {x.employee for x in driver_candidates(request)}:frappe.throw(_("Selected Driver is unavailable, unqualified, expired, or conflicts within the allocation buffer."))


def calculate_trip(trip):
    total_qty=total_cost=0
    settings=frappe.get_single("Fleet Settings")
    company_currency=frappe.get_cached_value("Company",trip.company,"default_currency")
    for row in trip.fuel_entries or []:
        if not settings.default_fuel_uom or row.uom!=settings.default_fuel_uom:frappe.throw(_("Fuel entries must use the configured Fleet Settings fuel UOM."))
        row.amount,row.base_amount=fuel_amounts(row,company_currency)
        total_qty+=flt(row.quantity);total_cost+=flt(row.base_amount)
    validate_fuel_references(trip,company_currency)
    trip.fuel_added=total_qty
    if trip.actual_return:
        if flt(trip.closing_odometer)<flt(trip.opening_odometer):frappe.throw(_("Closing Odometer cannot be less than Opening Odometer."))
        if flt(trip.closing_fuel)<0 or flt(trip.closing_fuel)>flt(trip.opening_fuel)+total_qty:frappe.throw(_("Closing fuel is outside the recorded fuel balance."))
        trip.distance=trip.closing_odometer-trip.opening_odometer;trip.fuel_used=flt(trip.opening_fuel)+total_qty-flt(trip.closing_fuel);trip.fuel_efficiency=trip.distance/trip.fuel_used if trip.fuel_used else 0
    return total_cost


def _conflict(field, resource, start, end, exclude):
    # field is internal, never provided by callers. Existing reservation buffer
    # is represented independently of the current request's buffer.
    assert field in ("vehicle","driver")
    return bool(frappe.db.sql(f"""select name from `tabVehicle Request`
        where name!=%s and docstatus=1 and {field}=%s
        and not exists (select 1 from `tabVehicle Trip` t where t.vehicle_request=`tabVehicle Request`.name and t.docstatus=1 and t.trip_status='Closed')
        and date_sub(required_from,interval coalesce(allocation_buffer,0) minute)<%s
        and date_add(required_until,interval coalesce(allocation_buffer,0) minute)>%s
        union select name from `tabVehicle Trip` where {field}=%s and docstatus=1
        and coalesce(vehicle_request,'')!=%s and trip_status!='Closed'
        and ((actual_departure is not null) or
             (planned_departure<%s and planned_return>%s)) limit 1""",
        (exclude or "",resource,end,start,resource,exclude or "",end,start)))


def _vehicle_conflict(vehicle,start,end,exclude):return _conflict("vehicle",vehicle,start,end,exclude)
def _driver_conflict(driver,start,end,exclude):return _conflict("driver",driver,start,end,exclude)


def _unsafe_vehicle(vehicle):
    # A corrective reinspection supersedes historical unsafe checks.
    rows=frappe.get_all("Vehicle Inspection",filters={"vehicle":vehicle,"docstatus":1},fields=["result"],order_by="inspection_date desc, creation desc, name desc",limit_page_length=1)
    return bool(rows and rows[0].result!="Ready")


def has_open_maintenance(asset):
    if not asset:return False
    return bool(frappe.db.exists("Asset Repair",{"asset":asset,"docstatus":["<",2],"repair_status":["!=","Completed"]})
      or frappe.db.exists("Asset Maintenance Log",{"asset_name":asset,"docstatus":["<",2],"maintenance_status":["in",["Planned","Overdue"]],"due_date":["<=",nowdate()]}))


def _has_class(profile,vehicle_class,date):
    rows=frappe.get_all("Driver Class",filters={"parent":profile,"parenttype":"Driver Profile","vehicle_class":vehicle_class},fields=["effective_from","effective_to"])
    return any((not r.effective_from or getdate(r.effective_from)<=getdate(date)) and (not r.effective_to or getdate(r.effective_to)>=getdate(date)) for r in rows)
