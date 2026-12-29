from __future__ import annotations
from frappe import _

import frappe


def is_administrator(user: str | None = None) -> bool:
    return (user or frappe.session.user) == "Administrator"


def require_administrator() -> None:
    if not is_administrator():
        frappe.throw(_("Only Administrator can use Feature Control Center."), frappe.PermissionError)


def feature_control_center_has_permission(doc=None, user=None, permission_type=None, ptype=None):
    return is_administrator(user)


def managed_state_has_permission(doc=None, user=None, permission_type=None, ptype=None):
    """System Managers may inspect managed state; only internal services may mutate it."""
    permission_type = ptype or permission_type
    if is_administrator(user):
        return True
    if permission_type not in (None, "read", "report", "export", "select"):
        return False
    return "System Manager" in frappe.get_roles(user or frappe.session.user)

