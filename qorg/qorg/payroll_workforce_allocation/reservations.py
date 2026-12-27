"""Payroll reservations use QOrg's existing parent/child commitment ledger."""
import json
import frappe
from frappe import _
from frappe.utils import flt
from .eligibility import available_budget
from qorg.qorg.finance_period_control.source_reconciliation import bounded_key, reverse_capacity

COST_CATEGORIES = {"Allocable Earning", "Employer Contribution"}


def lock_payroll_entry(name):
    frappe.db.get_value("Payroll Entry", name, "name", for_update=True)


def _groups(run):
    out = {}
    for row in run.result_rows:
        if row.budget_line and (row.get("component_classification") or row.get("component_category")) in COST_CATEGORIES:
            out[row.budget_line] = out.get(row.budget_line, 0) + flt(row.company_currency_amount)
    return {line: flt(amount, 2) for line, amount in out.items() if amount > 0.005}


def _ledger(run, line):
    key = bounded_key(f"PAYROLL|{run.name}|{line}")
    name = frappe.db.get_value("Commitment Ledger", {"source_key": key, "docstatus": ["<", 2]}, "name", for_update=True)
    return (frappe.get_doc("Commitment Ledger", name, for_update=True) if name else None), key


def _reserve(run, line, amount):
    doc, key = _ledger(run, line)
    if doc:
        originals = [r for r in doc.entries if r.reference_doctype == "Payroll Allocation Run" and r.reference_name == run.name and r.stage == "Reserved" and r.direction == "Increase"]
        if len(originals) != 1 or abs(flt(reverse_capacity(doc, originals[0])) - amount) > 0.005:
            frappe.throw(_("Existing payroll commitment does not match approved allocation."))
        return doc.name
    line_doc = frappe.get_doc("Budget Line", line)
    if frappe.db.get_value("Project", line_doc.project, "company") != run.company:
        frappe.throw(_("Budget Line must belong to the payroll company."))
    balance = available_budget(line, posting_date=run.posting_date or run.end_date)
    if balance["available"] + 0.005 < amount:
        frappe.throw(_("Budget Line {0} has {1} available but {2} is required.").format(line, balance["available"], amount))
    currency = frappe.get_cached_value("Company", run.company, "default_currency")
    doc = frappe.new_doc("Commitment Ledger")
    doc.update({"company": run.company, "project": line_doc.project, "budget_line": line, "currency": currency, "source_key": key, "budget_period": balance.get("period")})
    doc.append("entries", {"reference_doctype": "Payroll Allocation Run", "reference_name": run.name,
        "stage": "Reserved", "direction": "Increase", "posting_date": run.posting_date or run.end_date,
        "amount": amount, "base_amount": amount, "company_currency": currency,
        "budget_line": line, "project": line_doc.project, "funding_agreement": line_doc.get("funding_agreement"),
        "event_key": bounded_key(key+"|RESERVE"), "commitment_effect": "Increase Open Commitment",
        "commitment_period": balance.get("period"), "origin_period": balance.get("period"), "control_policy": balance.get("policy")})
    # Canonical ledger lifecycle is append-only; finance projection hooks run on save.
    doc.insert(ignore_permissions=True)
    return doc.name


def reserve_run(run):
    refs = []
    for line, amount in sorted(_groups(run).items()):
        frappe.db.get_value("Budget Line", line, "name", for_update=True)
        refs.append(_reserve(run, line, amount))
    run.commitment_status = "Reserved"
    run.commitment_references = json.dumps(refs)
    return refs


def verify_reservation(run):
    for line, amount in sorted(_groups(run).items()):
        frappe.db.get_value("Budget Line", line, "name", for_update=True)
        ledger, key = _ledger(run, line)
        if not ledger:
            frappe.throw(_("Payroll commitment is missing. Do not post before correcting reservation."))
        originals = [r for r in ledger.entries if r.stage == "Reserved" and r.direction == "Increase" and r.reference_doctype == "Payroll Allocation Run" and r.reference_name == run.name]
        if len(originals) != 1 or abs(reverse_capacity(ledger, originals[0])-amount) > 0.005:
            frappe.throw(_("Payroll reservation changed after approval. Review the commitment before posting."))
        if originals[0].get("commitment_period"):
            from qorg.qorg.finance_period_control.cross_period import resolve_event_period
            period = resolve_event_period(run.company, run.posting_date or run.end_date, ledger.project, "Actual", True, "Payroll Allocation Run")
            if period != originals[0].commitment_period:
                frappe.throw(_("Payroll actual and reservation periods differ. Review period resolution."))


def _release(run, reason):
    for line in sorted(_groups(run)):
        frappe.db.get_value("Budget Line", line, "name", for_update=True)
        ledger, key = _ledger(run, line)
        if not ledger:
            # Old runs without the canonical ledger need review, not fabricated events.
            if run.commitment_status in ("Reserved", "Posted"):
                frappe.throw(_("Missing payroll commitment ledger for {0}.").format(line))
            continue
        rows = [r for r in ledger.entries if r.stage == "Reserved" and r.direction == "Increase" and r.reference_doctype == "Payroll Allocation Run" and r.reference_name == run.name]
        for original in rows:
            amount = flt(reverse_capacity(ledger, original))
            if amount <= 0.005:
                continue
            ledger.append("entries", {"reference_doctype": "Payroll Allocation Run", "reference_name": run.name,
                "stage": "Reserved", "direction": "Decrease", "amount": amount, "base_amount": amount,
                "posting_date": run.posting_date or run.end_date, "company_currency": original.company_currency,
                "project": original.project, "budget_line": line, "funding_agreement": original.get("funding_agreement"),
                "event_key": bounded_key(key+"|"+reason+"|"+original.event_key), "reverses_event_key": original.event_key,
                "commitment_effect": "Decrease Open Commitment", "commitment_period": original.get("commitment_period"),
                "origin_period": original.get("origin_period"), "control_policy": original.get("control_policy")})
        ledger.save(ignore_permissions=True)


def mark_posted(run):
    # The submitted GL now consumes the budget. Remove the exact reservation.
    _release(run, "POSTED")
    run.db_set("commitment_status", "Posted", update_modified=False)


def release_run(run, reversed=False):
    status = "Reversed" if reversed else "Released"
    _release(run, status.upper())
    run.db_set("commitment_status", status, update_modified=False)
