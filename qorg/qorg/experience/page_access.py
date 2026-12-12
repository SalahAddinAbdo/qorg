"""Conservative company boundary for page APIs."""
import frappe


def validate_company(company, user):
    if not company:
        return None
    if user != frappe.session.user or user == "Guest":
        frappe.throw("Access denied", frappe.PermissionError)
    if not frappe.db.exists("Company", company):
        frappe.throw("Company not found", frappe.DoesNotExistError)
    if not frappe.has_permission("Company", "read", doc=company):
        frappe.throw("Company not permitted", frappe.PermissionError)
    # User Permissions can further restrict the company scope. An explicit
    # Company read permission check is necessary but not sufficient for every
    # linked document: individual providers must still enforce record access.
    return company
