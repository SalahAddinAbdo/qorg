import frappe
from frappe import _
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields
from qorg.qorg.employee_mobility.travel_fields import TRAVEL_FIELDS


def provision():
    _validate_conflicts()
    managed = {}
    for doctype, fields in TRAVEL_FIELDS.items():
        managed[doctype] = [dict(field, module="QOrg", is_system_generated=1) for field in fields]
    create_custom_fields(managed, update=True)
    return {doctype: len(fields) for doctype, fields in managed.items()}


def _validate_conflicts():
    for doctype, fields in TRAVEL_FIELDS.items():
        for field in fields:
            name = f"{doctype}-{field['fieldname']}"
            if not frappe.db.exists("Custom Field", name):
                continue
            existing = frappe.db.get_value("Custom Field", name, ["fieldtype", "options", "module", "is_system_generated"], as_dict=True)
            expected_options = field.get("options") or ""
            if existing.fieldtype != field["fieldtype"] or (existing.options or "") != expected_options:
                frappe.throw(_("Conflicting interface field {0}; remove or migrate it before provisioning.").format(name))
            if existing.module not in (None, "", "QOrg") or not existing.is_system_generated:
                frappe.throw(_("Field {0} exists but is not managed by this application.").format(name))
