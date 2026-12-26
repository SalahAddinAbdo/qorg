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
 own=f"`tabTrip Feedback`.reviewer={frappe.db.escape(employee)}" if employee else "1=0"
 if _privileged(user):
  return f"({own} or coalesce(`tabTrip Feedback`.confidential,1)=0)"
 return own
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
 if _feedback_manager(user):return True
 employee=frappe.db.get_value("Employee",{"user_id":user,"status":"Active"},"name")
 existing_reviewer=frappe.db.get_value("Trip Feedback",doc.name,"reviewer") if doc.name and not doc.is_new() else doc.reviewer
 if employee and employee==existing_reviewer and employee==doc.reviewer:
  return permission_type in (None,"read","print","email","select") or doc.docstatus==0
 if not _privileged(user):return False
 # Fleet operators may provision requests for passengers, but cannot read
 # another passenger's confidential response. The controller validates passengers.
 if permission_type=="create" and doc.is_new():
  return bool(doc.vehicle_trip and frappe.has_permission("Vehicle Trip","read",doc=doc.vehicle_trip,user=user))
 # Use persisted confidentiality too; a crafted write cannot unset it.
 stored=frappe.db.get_value("Trip Feedback",doc.name,"confidential") if doc.name else None
 return stored is not None and not stored and not doc.get("confidential") and existing_reviewer==doc.reviewer
