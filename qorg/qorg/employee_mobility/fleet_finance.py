"""Validate funding evidence without creating or duplicating native GL postings."""
from collections import defaultdict
from math import isfinite

import frappe
from frappe import _
from frappe.utils import flt


def currency_precision(doctype, field, currency):
    from frappe.model.meta import get_field_precision
    return get_field_precision(frappe.get_meta(doctype).get_field(field), currency=currency)


def fuel_amounts(row, company_currency):
    values = [flt(row.quantity), flt(row.unit_price), flt(row.exchange_rate)]
    if not all(isfinite(value) for value in values) or values[0] <= 0 or values[1] < 0 or values[2] <= 0:
        frappe.throw(_("Fuel quantity must be positive, price nonnegative and exchange rate positive in row {0}.").format(row.idx))
    if row.currency == company_currency and abs(values[2] - 1) > 0.000001:
        frappe.throw(_("Company-currency fuel exchange rate must equal one."))
    amount = flt(values[0] * values[1], currency_precision("Trip Fuel", "amount", row.currency))
    base = flt(amount * values[2], currency_precision("Trip Fuel", "base_amount", company_currency))
    return amount, base


def _source(doctype, name, company):
    fields = ["docstatus", "company"]
    if doctype == "Purchase Invoice":
        fields += ["supplier", "currency", "conversion_rate", "base_grand_total", "is_return"]
    else:
        fields += ["party_type", "party", "payment_type", "base_paid_amount"]
    source = frappe.db.get_value(doctype, name, fields, as_dict=True, for_update=True)
    if not source or source.docstatus != 1 or source.company != company:
        frappe.throw(_("Fuel payment reference must be submitted and belong to this company: {0}.").format(name))
    return source


def _existing_amount(field, reference, trip_name, *, direct_only=False):
    # Fixed field names only; child docstatus follows the parent on submit/cancel.
    assert field in ("purchase_invoice", "payment_entry")
    direct = "AND coalesce(purchase_invoice, '') = ''" if direct_only else ""
    rows = frappe.db.sql(f"""SELECT base_amount FROM `tabTrip Fuel`
        WHERE parenttype='Vehicle Trip' AND parentfield='fuel_entries' AND docstatus=1
        AND {field}=%s AND parent!=%s {direct} FOR UPDATE""", (reference, trip_name or ""))
    return sum(flt(row[0]) for row in rows)


def validate_fuel_references(trip, company_currency):
    rows = trip.fuel_entries or []
    refs = set()
    for row in rows:
        method = row.payment_method
        if method not in ("Cash", "Company Card", "Employee Paid", "Purchase Invoice", "Payment Entry"):
            frappe.throw(_("Select a valid fuel payment method."))
        if method == "Employee Paid" and (row.purchase_invoice or row.payment_entry):
            frappe.throw(_("Already linked fuel payments cannot be reimbursed through Vehicle Log."))
        if (method == "Purchase Invoice" and not row.purchase_invoice) or (method == "Payment Entry" and not row.payment_entry):
            frappe.throw(_("Select the accounting reference required by the fuel payment method."))
        if row.purchase_invoice:
            refs.add(("Purchase Invoice", row.purchase_invoice))
        if row.payment_entry:
            refs.add(("Payment Entry", row.payment_entry))
    # Lock each reference in a deterministic order before counting allocations.
    sources = {key: _source(*key, trip.company) for key in sorted(refs)}
    demand = defaultdict(float)
    for row in rows:
        invoice, payment = row.purchase_invoice, row.payment_entry
        if invoice:
            inv = sources["Purchase Invoice", invoice]
            if inv.is_return or inv.supplier != row.supplier or inv.currency != row.currency or abs(flt(inv.conversion_rate) - flt(row.exchange_rate)) > 0.000001:
                frappe.throw(_("Fuel invoice must match the supplier, currency and exchange rate and must not be a return."))
            demand["Purchase Invoice", invoice] += flt(row.base_amount)
        if payment:
            pay = sources["Payment Entry", payment]
            if pay.payment_type != "Pay" or pay.party_type != "Supplier" or pay.party != row.supplier:
                frappe.throw(_("Fuel Payment Entry must be a payment to the recorded supplier."))
            invoices = set(frappe.get_all("Payment Entry Reference", filters={"parent": payment,
                "parenttype": "Payment Entry", "reference_doctype": "Purchase Invoice"}, pluck="reference_name"))
            if invoice and invoice not in invoices:
                frappe.throw(_("The fuel Payment Entry does not settle the linked Purchase Invoice."))
            if not invoice:
                if invoices:
                    frappe.throw(_("Use the Purchase Invoice as the fuel cost source when the payment settles invoices."))
                demand["Payment Entry", payment] += flt(row.base_amount)
    if not demand:
        return
    precision = currency_precision("Trip Fuel", "base_amount", company_currency)
    for (doctype, name), amount in demand.items():
        source = sources[doctype, name]
        is_invoice = doctype == "Purchase Invoice"
        field = "purchase_invoice" if is_invoice else "payment_entry"
        limit = source.base_grand_total if is_invoice else source.base_paid_amount
        used = _existing_amount(field, name, trip.name, direct_only=not is_invoice)
        if flt(used + amount, precision) > flt(limit, precision):
            frappe.throw(_("Fuel allocations exceed the company-currency value of {0} {1}.").format(doctype, name))


def employee_paid_log_values(trip):
    """Use the native HRMS quantity * price reimbursement without rounding loss.

    The native log has just one fuel price and no foreign-currency field.
    Original receipts remain on the trip; only company-currency reimbursement
    flows into the native log. If native field precision cannot express an
    exact total, stop rather than silently over/underpay.
    """
    rows = [row for row in trip.fuel_entries or [] if row.payment_method == "Employee Paid"]
    if not rows:
        return {"fuel_qty": 0, "price": 0, "supplier": None, "invoice": None}
    company_currency = frappe.get_cached_value("Company", trip.company, "default_currency")
    quantity = sum(flt(row.quantity) for row in rows)
    total = sum(fuel_amounts(row, company_currency)[1] for row in rows)
    native = frappe.new_doc("Vehicle Log")
    qty = flt(quantity, native.precision("fuel_qty"))
    if qty <= 0 or abs(qty - quantity) > 0.000001:
        frappe.throw(_("Employee-paid fuel quantity cannot be represented accurately in the native Vehicle Log."))
    price = flt(total / qty, native.precision("price"))
    precision = currency_precision("Expense Claim Detail", "amount", company_currency)
    if flt(qty * price, precision) != flt(total, precision):
        frappe.throw(_("Native Vehicle Log price precision cannot represent the exact reimbursement. Request accounting review; no inaccurate claim was created."))
    suppliers = {row.supplier for row in rows}
    invoices = {row.invoice for row in rows}
    return {"fuel_qty": qty, "price": price,
            "supplier": next(iter(suppliers)) if len(suppliers) == 1 else None,
            "invoice": next(iter(invoices)) if len(invoices) == 1 and len(suppliers) == 1 else None}

@frappe.whitelist()
def make_vehicle_expense_claim(docname: str):
    """Delegate to HRMS, then correct company/currency for managed trip logs."""
    from hrms.hr.doctype.vehicle_log.vehicle_log import make_expense_claim
    claim = make_expense_claim(docname)  # native read/duplicate checks and amount mapping
    log = frappe.db.get_value("Vehicle Log", docname,
        ["qorg_vehicle_trip", "qorg_project", "docstatus"], as_dict=True)
    if not log or not log.qorg_vehicle_trip:
        return claim
    trip = frappe.get_doc("Vehicle Trip", log.qorg_vehicle_trip)
    if log.docstatus != 1 or trip.docstatus != 1:
        frappe.throw(_("Submit the linked Vehicle Log and Vehicle Trip before reimbursement."))
    # The native amount was computed in company currency from the managed log.
    # HRMS defaults can otherwise use the site's global currency.
    claim.update({"company": trip.company, "currency": frappe.get_cached_value("Company", trip.company, "default_currency"),
                  "exchange_rate": 1, "project": log.qorg_project or trip.project})
    return claim


def validate_managed_vehicle_claim(doc, method=None):
    if not doc.get("vehicle_log") or doc.docstatus == 2:
        return
    log = frappe.db.get_value("Vehicle Log", doc.vehicle_log,
        ["qorg_vehicle_trip", "docstatus", "employee"], as_dict=True, for_update=True)
    if not log or not log.qorg_vehicle_trip:
        return
    trip = frappe.get_doc("Vehicle Trip", log.qorg_vehicle_trip)
    currency = frappe.get_cached_value("Company", trip.company, "default_currency")
    if log.docstatus != 1 or trip.docstatus != 1 or doc.employee != log.employee or doc.employee != trip.driver or doc.company != trip.company:
        frappe.throw(_("Expense Claim must match the submitted trip, vehicle log, employee and company."))
    if doc.currency != currency or abs(flt(doc.exchange_rate) - 1) > 0.000001:
        frappe.throw(_("Use company currency and exchange rate one for managed Vehicle Log reimbursements."))
    if frappe.db.exists("Expense Claim", {"vehicle_log": doc.vehicle_log, "docstatus": ["<", 2], "name": ["!=", doc.name or ""]}):
        frappe.throw(_("An active Expense Claim already exists for this Vehicle Log."))
