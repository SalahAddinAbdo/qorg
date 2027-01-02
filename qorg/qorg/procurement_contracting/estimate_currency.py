"""Purchase request values in source currency and the company's base currency.

Use ERPNext's buying exchange rate on the request date, never a client rate.
A submitted estimate's server-generated snapshot remains stable across later
exchange-rate changes. Legacy rows without a snapshot use the dated rate.
"""
from decimal import Decimal
from math import isfinite


def company_currency(doc):
    import frappe
    currency = frappe.get_cached_value("Company", doc.get("company"), "default_currency")
    if not currency:
        frappe.throw(frappe._("Set the Company's default currency before estimating procurement."))
    return currency


def _number(value):
    from frappe.utils import flt
    return flt(value)


def _valid_rate(rate):
    return isfinite(rate) and rate > 0


def _dated_rate(doc, source, target, rates):
    import frappe
    from frappe.utils import nowdate
    date = doc.get("transaction_date") or doc.get("posting_date") or nowdate()
    key = (source, target, str(date))
    if key not in rates:
        from erpnext.setup.utils import get_exchange_rate
        rate = _number(get_exchange_rate(source, target, date, args="for_buying"))
        if not _valid_rate(rate):
            frappe.throw(frappe._(
                "No valid buying exchange rate from {0} to {1} on {2}. Set a Currency Exchange rate."
            ).format(source, target, date))
        rates[key] = rate
    return rates[key]


def request_estimate(doc, row, *, currency=None, rates=None, historical=False):
    """Resolve row amount with normal ERPNext rate fallback for unpriced native rows."""
    import frappe
    currency = currency or company_currency(doc)
    rates = rates if rates is not None else {}
    explicit_currency = row.get("custom_estimate_currency")
    unit_cost = _number(row.get("custom_estimated_unit_cost"))
    native_currency = doc.get("currency") or currency
    native_rate = _number(row.get("rate"))
    # Legacy requests often carry the default currency but no custom unit
    # estimate. A native positive ERPNext rate must not become a zero policy
    # value merely because the currency field was prefilled.
    native = not unit_cost and (not explicit_currency or explicit_currency == native_currency)
    if not historical and not unit_cost and native_rate and explicit_currency and explicit_currency != native_currency:
        frappe.throw(frappe._(
            "Enter an estimated unit cost in {0}, or select {1} to use the existing request rate."
        ).format(explicit_currency, native_currency))
    source = native_currency if native else (explicit_currency or currency)
    qty = _number(row.get("qty"))
    cost = native_rate if native else unit_cost
    if not isfinite(qty) or not isfinite(cost):
        frappe.throw(frappe._("Estimated procurement amounts must be finite and non-negative."))
    amount = float(Decimal(str(qty)) * Decimal(str(cost)))
    if historical:
        # Preserve submitted/legacy explicit amounts, including original row
        # rounding. An old zero default is not an actual estimate.
        stored_amount = _number(row.get("custom_estimated_amount"))
        if stored_amount:
            amount = stored_amount
    if not isfinite(amount) or amount < 0:
        frappe.throw(frappe._("Estimated procurement amounts must be finite and non-negative."))
    if source == currency or not amount:
        rate = 1.0 if source == currency else 0.0
    else:
        # Rates on historical submitted documents are server snapshots. Never
        # accept them for preview or editable drafts.
        snapshot = _number(row.get("custom_estimate_exchange_rate")) if historical else 0.0
        if historical and row.get("custom_estimate_base_currency") == currency and _valid_rate(snapshot):
            rate = snapshot
        elif historical and not explicit_currency and doc.get("currency") == source and _valid_rate(_number(doc.get("conversion_rate"))):
            rate = _number(doc.get("conversion_rate"))
        else:
            rate = _dated_rate(doc, source, currency, rates)
    return {"transaction_currency": source, "company_currency": currency,
            "transaction_amount": amount, "conversion_rate": rate,
            "base_amount": float(Decimal(str(amount)) * Decimal(str(rate)))}


def total_base_amount(estimates):
    return float(sum((Decimal(str(row["base_amount"])) for row in estimates), Decimal(0)))


def apply_estimate(row, estimate):
    row.custom_estimated_amount = estimate["transaction_amount"]
    row.custom_estimate_exchange_rate = estimate["conversion_rate"]
    row.custom_estimated_base_amount = estimate["base_amount"]
    row.custom_estimate_base_currency = estimate["company_currency"]
