from __future__ import annotations

import frappe
from frappe.handler import upload_file as frappe_upload_file

from qorg.qorg.attachment_policy.settings import force_public_attachments_enabled


@frappe.whitelist()
def upload_file():
    """Preserve Frappe's uploader while enforcing QOrg's optional public policy."""
    if force_public_attachments_enabled():
        frappe.form_dict.is_private = 0
    return frappe_upload_file()
