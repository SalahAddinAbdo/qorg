from __future__ import annotations

import frappe

LEGACY_LAYOUT = [
    "Employee Checkin-custom_section_break_gtgzd",
    "Employee Checkin-custom_column_break_k78qi",
    "Employee Checkin-custom_column_break_vvfy1",
    "Employee Checkin-custom_column_break_of7v5",
    "Employee Checkin-custom_column_break_2o2uf",
    "Employee Checkin-custom_section_break_gzgvf",
    "Employee Checkin-custom_column_break_w9jxd",
]
LEGACY_BUSINESS = {
    "Shift Location-custom_maximum_location_accuracy": ("Shift Location", "custom_maximum_location_accuracy", "qorg_maximum_location_accuracy"),
    "Employee Checkin-custom_source": ("Employee Checkin", "custom_source", "qorg_source"),
    "Employee Checkin-custom_attendance_location": ("Employee Checkin", "custom_attendance_location", "qorg_attendance_location"),
    "Employee Checkin-custom_distance_from_location": ("Employee Checkin", "custom_distance_from_location", "qorg_distance_from_location"),
    "Employee Checkin-custom_location_accuracy": ("Employee Checkin", "custom_location_accuracy", "qorg_location_accuracy"),
    "Employee Checkin-custom_location_validation": ("Employee Checkin", "custom_location_validation", "qorg_location_validation"),
    "Employee Checkin-custom_client_request_id": ("Employee Checkin", "custom_client_request_id", "qorg_client_request_id"),
    "Employee Checkin-custom_client_platform": ("Employee Checkin", "custom_client_platform", "qorg_client_platform"),
}


def _copy_column_values(doctype, old, new):
    meta = frappe.get_meta(doctype)
    if not (meta.has_field(old) and meta.has_field(new)):
        return
    table = frappe.qb.DocType(doctype)
    frappe.qb.update(table).set(table[new], table[old]).where(
        (table[new].isnull() | (table[new] == "")) & table[old].isnotnull()
    ).run()


def remove_legacy_ui_artifacts():
    removed = []
    # Re-parent existing child rows. Never recreate child rows or alter business dates.
    if frappe.db.exists("Custom Field", "Employee-custom_allowed_attendance_locations") and frappe.get_meta("Employee").has_field("qorg_allowed_attendance_locations"):
        detail = frappe.qb.DocType("Employee Attendance Location Detail")
        frappe.qb.update(detail).set(detail.parentfield, "qorg_allowed_attendance_locations").where(
            (detail.parenttype == "Employee") & (detail.parentfield == "custom_allowed_attendance_locations")
        ).run()

    for name, (doctype, old, new) in LEGACY_BUSINESS.items():
        if frappe.db.exists("Custom Field", name):
            _copy_column_values(doctype, old, new)
            frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
            removed.append(name)

    obsolete_fields = LEGACY_LAYOUT + [
        "Employee-custom_allowed_attendance_locations",
        "Employee-custom_attendance_locations",
        "Shift Location-custom_info",
    ]
    for name in obsolete_fields:
        if frappe.db.exists("Custom Field", name):
            frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
            removed.append(name)

    for doctype, name in (("Client Script", "Employee Checkin"), ("Web Page", "mobile-attendance")):
        if frappe.db.exists(doctype, name):
            frappe.delete_doc(doctype, name, ignore_permissions=True, force=True)
            removed.append(f"{doctype}:{name}")
    for name in ("Mobile Attendance Dashboard", "Mobile Attendance Submit"):
        if frappe.db.exists("Server Script", name):
            frappe.delete_doc("Server Script", name, ignore_permissions=True, force=True)
            removed.append(f"Server Script:{name}")
    frappe.clear_cache()
    return {"removed": removed}
