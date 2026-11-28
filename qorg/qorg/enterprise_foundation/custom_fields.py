from __future__ import annotations

from copy import deepcopy

from frappe.custom.doctype.custom_field.custom_field import (
    create_custom_fields as frappe_create_custom_fields,
)


def mark_app_owned(definitions: dict | None) -> dict:
    """Mark every Custom Field provisioned by QOrg as app-owned/system-generated.

    The copy prevents mutation of constants reused by provisioners. Frappe still
    stores these rows in `tabCustom Field` because the parent DocType is standard,
    but the records are protected and identified as QOrg-managed rather than as
    ad-hoc fields created from Customize Form.
    """
    managed = deepcopy(definitions or {})
    for rows in managed.values():
        for row in rows or []:
            row["module"] = "QOrg"
            row["is_system_generated"] = 1
    return managed


def create_custom_fields(definitions: dict | None, update: bool = True):
    return frappe_create_custom_fields(mark_app_owned(definitions), update=update)
