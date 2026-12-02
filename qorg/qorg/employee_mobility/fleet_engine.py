from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import add_to_date,get_datetime,getdate,nowdate,flt

def vehicle_candidates(request):
 settings=frappe.get_single("Fleet Settings");start=add_to_date(request.required_from,minutes=-int(settings.allocation_buffer or 0),as_datetime=True);end=add_to_date(request.required_until,minutes=int(settings.allocation_buffer or 0),as_datetime=True)
 filters={"qorg_operational_status":"Available"}
 if request.company:filters["company"]=request.company
 if request.branch:filters["qorg_branch"]=request.branch
 if request.vehicle_type:filters["qorg_vehicle_type"]=request.vehicle_type
 rows=frappe.get_all("Vehicle",filters=filters,fields=["name","qorg_capacity","qorg_asset","qorg_vehicle_type","qorg_branch"])
 return [row for row in rows if int(row.qorg_capacity or 0)>=int(request.capacity_required or 1) and not _vehicle_conflict(row.name,start,end,request.name) and not _unsafe_vehicle(row.name)]
def driver_candidates(request):
 settings=frappe.get_single("Fleet Settings");start=add_to_date(request.required_from,minutes=-int(settings.allocation_buffer or 0),as_datetime=True);end=add_to_date(request.required_until,minutes=int(settings.allocation_buffer or 0),as_datetime=True)
 profiles=frappe.get_all("Driver Profile",filters={"active":1,"company":request.company},fields=["name","employee","branch","license_expiry","training_expiry","fitness_expiry"])
 valid=[]
 for row in profiles:
  if request.branch and row.branch and row.branch!=request.branch:continue
  if getdate(row.license_expiry)<getdate(request.required_until):continue
  if settings.require_valid_training and row.training_expiry and getdate(row.training_expiry)<getdate(request.required_until):continue
  if settings.require_valid_fitness and row.fitness_expiry and getdate(row.fitness_expiry)<getdate(request.required_until):continue
  if request.required_class and not _has_class(row.name,request.required_class,request.required_until):continue
  if not _driver_conflict(row.employee,start,end,request.name):valid.append(row)
 return valid
def validate_allocation(request):
 settings=frappe.get_single("Fleet Settings");request.allocation_buffer=int(settings.allocation_buffer or 0)
 if request.vehicle and request.vehicle not in {x.name for x in vehicle_candidates(request)}:frappe.throw(_("Selected Vehicle is unavailable, unsuitable, under maintenance, unsafe, or conflicts within the allocation buffer."))
 if request.driver and request.driver not in {x.employee for x in driver_candidates(request)}:frappe.throw(_("Selected Driver is unavailable, unqualified, expired, or conflicts within the allocation buffer."))
def calculate_trip(trip):
 total_qty=total_cost=0
 for row in trip.fuel_entries or []:
  if min(flt(row.quantity),flt(row.unit_price))<0 or flt(row.exchange_rate)<=0:frappe.throw(_("Fuel quantity and price must be nonnegative and exchange rate positive in row {0}.").format(row.idx))
  row.amount=flt(row.quantity)*flt(row.unit_price);row.base_amount=flt(row.amount)*flt(row.exchange_rate);total_qty+=flt(row.quantity);total_cost+=flt(row.base_amount)
 trip.fuel_added=total_qty
 if trip.closing_odometer:
  trip.distance=trip.closing_odometer-trip.opening_odometer;trip.fuel_used=max(0,flt(trip.opening_fuel)+total_qty-flt(trip.closing_fuel));trip.fuel_efficiency=trip.distance/trip.fuel_used if trip.fuel_used else 0
 return total_cost
def _vehicle_conflict(vehicle,start,end,exclude):
 return bool(frappe.db.sql("""select name from `tabVehicle Request` where name!=%s and docstatus=1 and vehicle=%s and required_from<%s and required_until>%s union select name from `tabVehicle Trip` where vehicle=%s and docstatus=1 and actual_return is null and planned_departure<%s and planned_return>%s limit 1""",(exclude or "",vehicle,end,start,vehicle,end,start)))
def _driver_conflict(driver,start,end,exclude):
 return bool(frappe.db.sql("""select name from `tabVehicle Request` where name!=%s and docstatus=1 and driver=%s and required_from<%s and required_until>%s union select name from `tabVehicle Trip` where driver=%s and docstatus=1 and actual_return is null and planned_departure<%s and planned_return>%s limit 1""",(exclude or "",driver,end,start,driver,end,start)))
def _unsafe_vehicle(vehicle):return bool(frappe.db.exists("Vehicle Inspection",{"vehicle":vehicle,"docstatus":1,"result":"Unsafe"}))
def _has_class(profile,vehicle_class,date):
 rows=frappe.get_all("Driver Class",filters={"parent":profile,"parenttype":"Driver Profile","vehicle_class":vehicle_class},fields=["effective_from","effective_to"])
 return any((not r.effective_from or getdate(r.effective_from)<=getdate(date)) and (not r.effective_to or getdate(r.effective_to)>=getdate(date)) for r in rows)
