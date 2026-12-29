import frappe


def query_condition(user=None):
    user = user or frappe.session.user
    if user == "Guest":
        return "1=0"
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
    if user == "Guest":
        return False
    employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")

    def in_scope(row):
        return bool(row and (user in {row.get("owner"), row.get("custom_current_responsible_user")}
                            or employee and employee == row.get("employee")))

    if doc.name and not doc.is_new():
        stored = frappe.db.get_value(doc.doctype, doc.name,
                                     ["owner", "custom_current_responsible_user", "employee"], as_dict=True)
        if not in_scope(stored):
            return False
    return in_scope(doc)
