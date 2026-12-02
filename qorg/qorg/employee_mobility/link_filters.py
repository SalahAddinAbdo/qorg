import frappe
from frappe import _
from frappe.utils import getdate

def validate_employee(employee,company=None,branch=None):
 row=frappe.db.get_value("Employee",employee,["status","company","branch"],as_dict=True)
 if not row or row.status!="Active":frappe.throw(_("Select an active Employee."))
 if company and row.company!=company:frappe.throw(_("Employee must belong to Company {0}.").format(company))
 if branch and row.branch and row.branch!=branch:frappe.throw(_("Employee branch does not match the document branch."))
 return row

def validate_project(project,company=None):
 if not project:return
 row=frappe.db.get_value("Project",project,["company","status","expected_start_date","expected_end_date"],as_dict=True)
 if not row:frappe.throw(_("Project does not exist."))
 if company and row.company and row.company!=company:frappe.throw(_("Project company does not match document company."))
 if row.status in ("Cancelled","Completed"):frappe.throw(_("Select an open Project."))
 return row

def validate_task(task,project,date=None):
 if not task:return
 row=frappe.db.get_value("Task",task,["project","status","exp_start_date","exp_end_date"],as_dict=True)
 if not row or row.project!=project:frappe.throw(_("Task must belong to the selected Project."))
 if row.status in ("Cancelled","Completed"):frappe.throw(_("Select an open Task."))
 if date and ((row.exp_start_date and getdate(date)<getdate(row.exp_start_date)) or (row.exp_end_date and getdate(date)>getdate(row.exp_end_date))):frappe.throw(_("Task is outside its planned period."))

def validate_budget_line(name,project):
 if not name:return
 row=frappe.db.get_value("Budget Line",name,["project","is_group"],as_dict=True)
 if not row or row.project!=project or row.is_group:frappe.throw(_("Budget Line must be a non-group line for the selected Project."))

def validate_funding_agreement(name,project,date=None):
 if not name:return
 row=frappe.db.get_value("Funding Agreement",name,["project","start_date","end_date"],as_dict=True)
 if not row or (row.project and row.project!=project):frappe.throw(_("Funding Agreement must belong to the selected Project."))
 if date and ((row.start_date and getdate(date)<getdate(row.start_date)) or (row.end_date and getdate(date)>getdate(row.end_date))):frappe.throw(_("Funding Agreement is not effective on the travel date."))
