"""Read-only draft preview, using exactly the server-side valuation rules."""
import frappe
from .estimate_currency import company_currency, request_estimate, total_base_amount


@frappe.whitelist()
def preview_request_estimates(company, transaction_date, items):
    if not (frappe.has_permission("Material Request", "create")
            or frappe.has_permission("Material Request", "write")):
        frappe.throw(frappe._("Not permitted to estimate Material Requests."), frappe.PermissionError)
    frappe.get_doc("Company", company).check_permission("read")
    rows = frappe.parse_json(items)
    if not isinstance(rows, list) or len(rows) > 1000 or any(not isinstance(row, dict) for row in rows):
        frappe.throw(frappe._("Invalid Material Request estimate rows."))
    doc = {"company": company, "transaction_date": transaction_date}
    currency = company_currency(doc)
    rates = {}
    result = [request_estimate(doc, row, currency=currency, rates=rates) for row in rows]
    return {"rows": result, "total": total_base_amount(result)}
