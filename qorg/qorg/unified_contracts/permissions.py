from __future__ import annotations

import frappe

PRIVILEGED = {"System Manager", "HR Manager", "Procurement Manager", "Accounts Manager", "Auditor"}


def contract_query_condition(user=None):
    user = user or frappe.session.user
    if user == "Administrator" or PRIVILEGED.intersection(frappe.get_roles(user)):
        return ""
    if user == "Guest":
        return "1=0"
    esc = frappe.db.escape(user)
    employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
    employee_clause = f" OR (`tabContract`.`party_type`='Employee' AND `tabContract`.`party_name`={frappe.db.escape(employee)})" if employee else ""
    return f"(coalesce(`tabContract`.`qorg_confidential`,0)=0 OR `tabContract`.`qorg_contract_manager`={esc} OR `tabContract`.`qorg_legal_owner`={esc} OR `tabContract`.`party_user`={esc}{employee_clause})"


def contract_has_permission(doc, user=None, permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    user = user or frappe.session.user
    if user == "Administrator" or PRIVILEGED.intersection(frappe.get_roles(user)):
        return True
    if user == "Guest":
        return False
    if doc.name and not doc.is_new():
        doc = frappe.get_doc(doc.doctype, doc.name)
    if not doc.get("qorg_confidential"):
        return True
    if user in {doc.get("qorg_contract_manager"), doc.get("qorg_legal_owner"), doc.get("party_user")}:
        return True
    employee = frappe.db.get_value("Employee", {"user_id": user}, "name")
    if employee and doc.get("party_type") == "Employee" and doc.get("party_name") == employee:
        return permission_type in {None, "read", "select", "print", "email"}
    return False
