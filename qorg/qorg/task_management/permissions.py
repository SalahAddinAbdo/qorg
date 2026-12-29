from __future__ import annotations

import frappe

from qorg.qorg.task_management.scope import (
    can_manage_employee, descendants, employee_for_user,
)
from qorg.qorg.task_management.settings import get_settings
from qorg.qorg.task_management.services import request_status

READ_TYPES = (None, "read", "select", "report", "print", "email", "export")
WRITE_TYPES = ("write", "create", "import")


def _admin(user, settings=None):
    settings = settings or get_settings()
    return user == "Administrator" or settings.administrative_role in frappe.get_roles(user)


def task_query_condition(user=None):
    user = user or frappe.session.user
    settings = get_settings()
    if not int(settings.enabled or 0) or _admin(user, settings):
        return ""
    employee = employee_for_user(user)
    employees = descendants(employee, True) if employee else []
    employee_sql = ",".join(frappe.db.escape(value) for value in employees) or "''"
    user_sql = frappe.db.escape(user)
    return (
        "(`tabTask`.`owner`={u} OR `tabTask`.`custom_user_id`={u} "
        "OR `tabTask`.`custom_assign_to` IN ({e}) "
        "OR EXISTS (SELECT 1 FROM `tabDocShare` ds "
        "WHERE ds.share_doctype='Task' AND ds.share_name=`tabTask`.name "
        "AND ds.user={u} AND ds.read=1))"
    ).format(u=user_sql, e=employee_sql)


def has_task_permission(doc, user=None, permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    user = user or frappe.session.user
    settings = get_settings()
    if not int(settings.enabled or 0) or _admin(user, settings):
        return True
    if permission_type in ("delete", "cancel", "submit", "amend", "share", "set_user_permissions"):
        return False
    # _save checks permission before loading the previous document; never trust
    # the submitted owner/assignee fields for an existing task.
    if not doc.is_new():
        stored = frappe.db.get_value("Task", doc.name, ["owner", "custom_user_id", "custom_assign_to"], as_dict=True)
        if not stored:
            return False
    else:
        stored = doc
    employee = employee_for_user(user)
    in_scope = bool(employee and stored.get("custom_assign_to") in descendants(employee, True))
    shared_read = bool(frappe.db.exists(
        "DocShare", {"share_doctype": "Task", "share_name": doc.name, "user": user, "read": 1}
    ))
    if permission_type in READ_TYPES:
        return bool(stored.get("owner") == user or stored.get("custom_user_id") == user or in_scope or shared_read)
    if permission_type in WRITE_TYPES:
        # Supervisors receive read access only. Supervisor Remarks are saved
        # exclusively through the restricted API endpoint.
        return bool(stored.get("owner") == user or stored.get("custom_user_id") == user)
    # An unclassified permission type must not become an implicit v16 denial.
    return True


def request_query_condition(user=None):
    user = user or frappe.session.user
    if _admin(user):
        return ""
    employee = employee_for_user(user)
    employees = descendants(employee, True) if employee else []
    employee_sql = ",".join(frappe.db.escape(value) for value in employees) or "''"
    return (
        "(`tabTask Assignment Request`.`requested_by_user`={u} "
        "OR `tabTask Assignment Request`.`requested_assignee` IN ({e}))"
    ).format(u=frappe.db.escape(user), e=employee_sql)


def has_request_permission(doc, user=None, permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    user = user or frappe.session.user
    if _admin(user):
        return True
    persisted = frappe.get_doc(doc.doctype, doc.name) if not doc.is_new() else doc
    is_requester = persisted.requested_by_user == user
    can_supervise = can_manage_employee(persisted.requested_assignee, user)
    if permission_type in READ_TYPES:
        return bool(is_requester or can_supervise)
    if permission_type == "create":
        return not doc.get("requested_by_user") or is_requester
    if permission_type == "write":
        state = request_status(persisted)
        if state in ("Draft", None, ""):
            return is_requester
        if state == "Pending Approval":
            return can_supervise
        return False
    if permission_type in ("delete", "cancel"):
        return bool(is_requester and request_status(persisted) == "Draft")
    # An unclassified permission type must not become an implicit v16 denial.
    return True
