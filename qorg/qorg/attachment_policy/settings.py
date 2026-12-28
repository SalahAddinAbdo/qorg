from __future__ import annotations

import frappe
from frappe.utils import cint

from qorg.qorg.enterprise_foundation.idempotent_provisioning import (
    create_custom_fields_if_changed,
)

FIELDNAME = "qorg_force_public_attachments"

CUSTOM_FIELDS = {
    "System Settings": [
        {
            "fieldname": FIELDNAME,
            "label": "Force Uploaded Attachments to Public",
            "fieldtype": "Check",
            "default": "0",
            "insert_after": "allow_guests_to_upload_files",
            "description": (
                "When enabled, the attachment policy hides the Private control in the upload dialog "
                "and forces new uploads to be public. Existing files are not changed."
            ),
            "is_system_generated": 1,
            "module": "QOrg",
        }
    ]
}


def provision_attachment_policy_settings():
    result = create_custom_fields_if_changed(CUSTOM_FIELDS, update=True)
    frappe.clear_cache(doctype="System Settings")
    return result


def force_public_attachments_enabled() -> bool:
    if not frappe.get_meta("System Settings").has_field(FIELDNAME):
        return False
    return bool(cint(frappe.db.get_single_value("System Settings", FIELDNAME)))
