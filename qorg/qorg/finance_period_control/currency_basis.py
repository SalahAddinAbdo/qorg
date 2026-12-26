"""Keep base-currency budget comparisons and line-currency reports explicit."""
import frappe
from frappe.utils import flt


def line_rate(line, company_currency):
    currency=line.get("currency") or company_currency
    if currency==company_currency:return 1.0
    rate=flt(line.get("exchange_rate"))
    if line.get("base_currency")!=company_currency or rate<=0:
        frappe.throw("Budget Line requires a valid approved exchange rate to compare company-currency amounts.")
    return rate


def amount_in_base(line,amount,currency,company_currency):
    currency=currency or line.get("currency") or company_currency
    if currency==company_currency:return flt(amount)
    if currency!=line.get("currency"):
        frappe.throw("Budget Period allocation currency must match the Budget Line or Company currency.")
    return flt(amount)*line_rate(line,company_currency)


def period_allocation_base(line,period,company_currency):
    return sum(amount_in_base(line,row.allocated_amount,row.get("currency"),company_currency)
               for row in line.get("period_allocations") or [] if row.budget_period==period)
