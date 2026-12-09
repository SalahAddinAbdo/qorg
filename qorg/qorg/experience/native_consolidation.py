"""Idempotent cleanup for the retired parallel QOrg home page."""
import frappe
RETIRED_PAGE = "qorg-home"
def remove_retired_parallel_home():
    if frappe.db.exists("Page", RETIRED_PAGE):
        frappe.delete_doc("Page", RETIRED_PAGE, ignore_permissions=True, force=True)
