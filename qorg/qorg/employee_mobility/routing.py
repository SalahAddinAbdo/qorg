import frappe
from frappe import _

def employee_user(employee):
 user=frappe.db.get_value("Employee",employee,"user_id")
 if not user or user=="Guest" or not frappe.db.get_value("User",user,"enabled"):
  frappe.throw(_("Employee {0} has no enabled User account.").format(employee))
 return user

def resolve_supervisor(employee):
 reports_to=frappe.db.get_value("Employee",employee,"reports_to")
 if not reports_to:frappe.throw(_("Configure Reports To for Employee {0} before workflow submission.").format(employee))
 return employee_user(reports_to)

def set_initial_responsibility(doc):
 if doc.is_new():
  # Vehicle Request has a requester Link, not an employee Link. Frappe
  # raises AttributeError for undeclared fields; read optional fields via get.
  employee = doc.get("requester") if doc.doctype == "Vehicle Request" else doc.get("employee") or doc.get("requester")
  if not employee:
   frappe.throw(_("Select the requesting employee before assigning workflow responsibility."))
  doc.custom_current_responsible_user=resolve_supervisor(employee)
  if doc.meta.has_field("custom_previous_responsible_user"):
   doc.custom_previous_responsible_user=None
  doc.flags.qorg_allow_initial_responsible_user=True
