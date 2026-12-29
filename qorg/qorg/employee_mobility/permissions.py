import frappe


def query_condition(user=None):
    user = user or frappe.session.user
    if user == "Administrator" or set(frappe.get_roles(user)).intersection({"HR Manager", "HR User", "System Manager"}):
        return ""
    employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
    escaped_user = frappe.db.escape(user)
    if not employee:
        return f"(`tabEmployee Time Permission`.owner={escaped_user} or `tabEmployee Time Permission`.custom_current_responsible_user={escaped_user})"
    escaped_employee = frappe.db.escape(employee)
    return f"(`tabEmployee Time Permission`.employee={escaped_employee} or `tabEmployee Time Permission`.owner={escaped_user} or `tabEmployee Time Permission`.custom_current_responsible_user={escaped_user})"


def has_permission(doc, user=None, permission_type=None, ptype=None):
    user = user or frappe.session.user
    if user == "Administrator" or set(frappe.get_roles(user)).intersection({"HR Manager", "HR User", "System Manager"}):
        return True
    if user in {doc.owner, doc.custom_current_responsible_user}:
        return True
    employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
    return bool(employee and employee == doc.employee)
