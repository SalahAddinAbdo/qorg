from __future__ import annotations

import frappe
from frappe.custom.doctype.custom_field.custom_field import create_custom_fields

WORKFLOW_DOCTYPES = (
    "Employee Time Permission",
    "Travel Request",
    "Travel Report",
    "Vehicle Request",
    "Vehicle Trip",
    "Vehicle Inspection",
    "Trip Feedback",
)


def ensure_workflow_fields() -> dict[str, str]:
    """Ensure every managed workflow state field exists before workflow/notification creation.

    Existing compatible fields are preserved. Missing fields are created idempotently.
    An incompatible field is a hard conflict and migration stops before partial workflow setup.
    """
    result = {}
    fields_to_create = {}

    for doctype in WORKFLOW_DOCTYPES:
        if not frappe.db.exists("DocType", doctype):
            frappe.throw(f"Employee Mobility workflow DocType is missing: {doctype}")

        meta = frappe.get_meta(doctype)
        field = meta.get_field("workflow_state")
        if field:
            if field.fieldtype not in ("Link", "Data"):
                frappe.throw(
                    f"Incompatible workflow state field: {doctype}.workflow_state "
                    f"is {field.fieldtype}; expected Link or Data."
                )
            if field.fieldtype == "Link" and field.options != "Workflow State":
                frappe.throw(
                    f"Incompatible workflow state link: {doctype}.workflow_state "
                    f"points to {field.options}; expected Workflow State."
                )
            result[doctype] = "preserved"
            continue

        fields_to_create[doctype] = [{
            "fieldname": "workflow_state",
            "label": "Workflow State",
            "fieldtype": "Link",
            "options": "Workflow State",
            "read_only": 1,
            "in_list_view": 1,
            "in_standard_filter": 1,
            "allow_on_submit": 1,
            "module": "QOrg",
            "is_system_generated": 1,
        }]
        result[doctype] = "created"

    if fields_to_create:
        create_custom_fields(fields_to_create, update=True)
        frappe.clear_cache()

    for doctype in WORKFLOW_DOCTYPES:
        if not frappe.get_meta(doctype, cached=False).has_field("workflow_state"):
            frappe.throw(f"Failed to create required workflow field: {doctype}.workflow_state")

    return result
