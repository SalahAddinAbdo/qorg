import frappe
from frappe import _

def get_context(context):
    context.no_cache=1
    if frappe.session.user=="Guest":
        frappe.local.flags.redirect_location="/login?redirect-to=/mobile-attendance"
        raise frappe.Redirect
    context.title=_("Attendance Check-in")
    return context
