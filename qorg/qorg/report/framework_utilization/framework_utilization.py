import frappe
from frappe import _
from frappe.utils import flt


def execute(filters=None):
    filters = filters or {}
    columns = [
        {"label": _("Agreement"), "fieldname": "name", "fieldtype": "Link", "width": 180, "options": "Framework Agreement"},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 120},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 95},
        {"label": _("Ceiling"), "fieldname": "total_ceiling", "fieldtype": "Currency", "options": "currency", "width": 130},
        {"label": _("Consumed"), "fieldname": "consumed_amount", "fieldtype": "Currency", "options": "currency", "width": 130},
        {"label": _("Remaining"), "fieldname": "remaining_amount", "fieldtype": "Currency", "options": "currency", "width": 130},
        {"label": _("Valid From"), "fieldname": "valid_from", "fieldtype": "Date", "width": 100},
        {"label": _("Valid To"), "fieldname": "valid_to", "fieldtype": "Date", "width": 100},
    ]
    data = frappe.get_list("Framework Agreement",
        fields=["name", "status", "currency", "total_ceiling", "valid_from", "valid_to"],
        filters={k: v for k, v in filters.items() if v and k in {"company", "project", "status", "currency", "name"}},
        order_by="modified desc", limit_page_length=0)
    # Only aggregate for agreements visible to the caller. Do not trust old
    # stored counters, which were not maintained in older QOrg releases.
    for row in data:
        result = frappe.db.sql("""select coalesce(sum(amount),0) from `tabFramework Call Off`
            where framework_agreement=%s and docstatus=1""", (row.name,))
        row.consumed_amount = flt(result[0][0]) if result else 0
        row.remaining_amount = flt(row.total_ceiling) - row.consumed_amount
    return columns, data
