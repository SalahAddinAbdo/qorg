from __future__ import annotations

import frappe
from frappe import _

RESPONSIBLE_FIELD = "custom_current_responsible_user"
PREVIOUS_FIELD = "custom_previous_responsible_user"
BYPASS_ROLES = {"System Manager", "Workflow Admin"}


def validate_responsible_user(doc, method=None):
    """Protect workflow documents without blocking migrations or valid transitions.

    The database value is authoritative. A valid transition may change the field
    from the current user to the next responsible user in the same save.
    """
    if not doc.meta.has_field(RESPONSIBLE_FIELD):
        return

    fields = [RESPONSIBLE_FIELD]
    if doc.meta.has_field(PREVIOUS_FIELD):
        fields.append(PREVIOUS_FIELD)
    if doc.is_new():
        if not getattr(doc.flags, "qorg_allow_initial_responsible_user", False):
            for field in fields:
                doc.set(field, None)
        return
    if _must_bypass(doc) or not _has_active_workflow(doc.doctype):
        return
    if getattr(doc.flags, "qorg_atomic_workflow_handoff", False):
        return

    stored = frappe.db.get_value(doc.doctype, doc.name, fields, as_dict=True) or {}
    if any((stored.get(field) or "") != (doc.get(field) or "") for field in fields):
        frappe.throw(_("Responsibility fields can only be changed through an authorized workflow action."),
                     frappe.PermissionError)
    responsible = stored.get(RESPONSIBLE_FIELD)
    if responsible and responsible != frappe.session.user and not can_override_responsibility():
        frappe.throw(_("Only the current responsible user can modify this workflow document. Current responsible user: {0}").format(responsible),
                     frappe.PermissionError)


def can_override_responsibility(user=None):
    user = user or frappe.session.user
    if user == "Administrator":
        return True
    return bool(BYPASS_ROLES.intersection(frappe.get_roles(user)))


def _must_bypass(doc):
    if frappe.session.user == "Guest":
        return False
    if getattr(frappe.flags, "in_migrate", False):
        return True
    if getattr(frappe.flags, "in_install", False):
        return True
    if getattr(frappe.flags, "in_patch", False):
        return True
    if getattr(doc.flags, "ignore_permissions", False):
        return True
    if getattr(doc.flags, "ignore_validate", False):
        return True
    return False


def _has_active_workflow(doctype):
    return bool(frappe.db.exists("Workflow", {"document_type": doctype, "is_active": 1}))
