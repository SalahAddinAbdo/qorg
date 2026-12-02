import frappe

def can_view_feedback_identity(doc,user=None):
 user=user or frappe.session.user
 return user=="Administrator" or bool(set(frappe.get_roles(user)).intersection({"Fleet Manager","HR Manager","System Manager"})) or frappe.db.get_value("Employee",doc.reviewer,"user_id")==user

def scrub_feedback(row,user=None):
 if row.get("confidential") and not can_view_feedback_identity(frappe._dict(row),user):
  row["reviewer"]=None;row["reviewer_user"]=None
 return row
