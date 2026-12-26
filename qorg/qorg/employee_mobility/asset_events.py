import frappe

def refresh_from_asset(doc,method=None):
 asset=doc.get("asset") or doc.get("asset_name")
 if not asset or not frappe.get_meta("Vehicle").has_field("qorg_asset"):return
 for vehicle in frappe.get_all("Vehicle",filters={"qorg_asset":asset},pluck="name"):
  from qorg.qorg.employee_mobility.fleet_api import refresh_vehicle_status
  refresh_vehicle_status(vehicle)
