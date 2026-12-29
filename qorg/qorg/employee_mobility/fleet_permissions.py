import frappe

def _privileged(user):
 return user=="Administrator" or bool(set(frappe.get_roles(user)).intersection({"Fleet Manager","Fleet User","HR Manager","System Manager"}))
def request_query(user=None):
 user=user or frappe.session.user
 if _privileged(user):return ""
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return f"`tabVehicle Request`.requester={frappe.db.escape(employee or '')}"
def trip_query(user=None):
 user=user or frappe.session.user
 if _privileged(user):return ""
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return f"`tabVehicle Trip`.driver={frappe.db.escape(employee or '')}"
def _feedback_manager(user):
 return user=="Administrator" or bool(set(frappe.get_roles(user)).intersection({"Fleet Manager","HR Manager","System Manager"}))

def feedback_query(user=None):
 user=user or frappe.session.user
 if _feedback_manager(user):return ""
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 own=f"(`tabTrip Feedback`.reviewer={frappe.db.escape(employee)} and `tabTrip Feedback`.reviewer_user={frappe.db.escape(user)})" if employee else "1=0"
 if _privileged(user):
  return f"({own} or (coalesce(`tabTrip Feedback`.confidential,1)=0 and `tabTrip Feedback`.docstatus=1))"
 return own
def has_request(doc,user=None,permission_type=None,ptype=None):
 user=user or frappe.session.user
 if _privileged(user):return True
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return bool(employee and employee==doc.requester)
def has_trip(doc,user=None,permission_type=None,ptype=None):
 user=user or frappe.session.user
 if _privileged(user):return True
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return bool(employee and employee==doc.driver)
def has_feedback(doc, user=None, ptype=None, permission_type=None):
    # Frappe v16 supplies ptype (not permission_type).
    user = user or frappe.session.user
    permission = ptype or permission_type or "read"
    if user == "Guest":
        return False
    employee = frappe.db.get_value("Employee", {"user_id": user, "status": "Active"}, "name")
    if doc.is_new():
        # Direct creation is for the passenger only. Manager requests use the
        # narrowly scoped server method, not the unrestricted create permission.
        if permission == "create":
            return bool(employee and (not doc.reviewer or employee == doc.reviewer))
        return bool(employee and employee == doc.reviewer)
    stored = frappe.db.get_value("Trip Feedback", doc.name,
                                 ["reviewer", "reviewer_user", "docstatus", "confidential"], as_dict=True)
    if not stored or stored.reviewer != doc.reviewer:
        return False
    own = bool(employee and employee == stored.reviewer and stored.reviewer_user == user)
    manager = _feedback_manager(user)
    if permission in ("read", "select", "print", "email"):
        return own or manager or (_privileged(user) and stored.docstatus == 1 and not stored.confidential and not doc.get("confidential"))
    if permission in ("write", "submit"):
        return (own and stored.docstatus == 0) or (manager and permission == "write" and stored.docstatus == 1)
    if permission == "cancel":
        return manager and stored.docstatus == 1
    if permission == "delete":
        return manager and stored.docstatus == 0
    return False
