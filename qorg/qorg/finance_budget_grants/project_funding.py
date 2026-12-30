"""Authoritative amounts in the project's reporting currency."""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt
from .currency import company_currency, currency_precision, quantize, resolve_exchange_rate

APPROVED = {"Approved", "Partially Approved"}
SOURCE_FIELDS = {
    "donor": "donor",
    "agreement_reference": "agreement_reference",
    "agreement_currency": "donor_currency",
    "agreement_amount": "approved_amount_donor_currency",
    "start_date": "funding_start_date",
    "end_date": "funding_end_date",
    "eligibility_start_date": "eligibility_start_date",
    "eligibility_end_date": "eligibility_end_date",
    "flexibility_percent": "flexibility_percent",
}
DERIVED_FIELDS = ("project_currency", "exchange_rate", "approved_amount_project_currency", "contribution_percentage")
SYNC_FIELDS = tuple(SOURCE_FIELDS.values()) + ("funding_agreement",) + DERIVED_FIELDS


def reporting_currency(project):
    return project.get("custom_project_currency") or company_currency(project.company)


def hydrate_source_row(row, agreement, project):
    """The agreement rate is donor → company, not necessarily donor → project."""
    base = company_currency(project.company)
    target = reporting_currency(project)
    source = agreement.agreement_currency
    if target == source:
        rate = 1.0
    else:
        rate = flt(agreement.exchange_rate)
        if rate <= 0:
            frappe.throw(_("A positive approved exchange rate is required for {0}.").format(agreement.name))
        if target != base:
            result = resolve_exchange_rate(base, target, agreement.exchange_rate_date or agreement.start_date)
            rate *= result.rate
    for source_field, target_field in SOURCE_FIELDS.items():
        row.set(target_field, agreement.get(source_field))
    row.set("funding_agreement", agreement.name)
    row.set("project_currency", target)
    row.set("exchange_rate", rate)


def recalculate_project_funding(project):
    """Use approved pipeline rows only; all amounts use one reporting currency."""
    rows = project.get("custom_funding_sources") or []
    if not rows:
        previous = project.get_doc_before_save()
        if previous and previous.get("custom_funding_sources"):
            project.set("custom_approved_funding_amount", 0)
        return
    target = reporting_currency(project)
    precision = currency_precision(target, project.company)
    for row in rows:
        amount = flt(row.approved_amount_donor_currency)
        rate = 1.0 if row.donor_currency == target else flt(row.exchange_rate)
        if amount < 0 or (amount and (not row.donor_currency or rate <= 0)):
            frappe.throw(_("Funding Amount must be nonnegative and Exchange Rate positive in row {0}.").format(row.idx))
        row.set("project_currency", target)
        row.set("exchange_rate", rate)
        row.set("approved_amount_project_currency", quantize(amount * rate, precision))
    total = quantize(sum(row.approved_amount_project_currency for row in rows
                         if row.funding_status in APPROVED), precision)
    project.set("custom_approved_funding_amount", total)
    for row in rows:
        contribution = row.approved_amount_project_currency / total * 100 if total and row.funding_status in APPROVED else 0
        row.set("contribution_percentage", flt(contribution, 4))
