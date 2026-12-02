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
def feedback_query(user=None):
 user=user or frappe.session.user
 if _privileged(user):return ""
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return f"(`tabTrip Feedback`.reviewer={frappe.db.escape(employee or '')} or `tabTrip Feedback`.confidential=0)"
def has_request(doc,user=None,permission_type=None):
 user=user or frappe.session.user
 if _privileged(user):return True
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return bool(employee and employee==doc.requester)
def has_trip(doc,user=None,permission_type=None):
 user=user or frappe.session.user
 if _privileged(user):return True
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return bool(employee and employee==doc.driver)
def has_feedback(doc,user=None,permission_type=None):
 user=user or frappe.session.user
 if _privileged(user):return True
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 return bool(employee and employee==doc.reviewer)
