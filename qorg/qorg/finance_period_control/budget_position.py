"""Read-only life-to-date budget position; independent of enforcement policy.

The commitment ledger remains the source of submitted reservations. Saved draft
claims and approved unposted service accruals are estimates, not reservations.
"""
from collections import defaultdict

import frappe
from frappe import _
from frappe.utils import flt, now

from .actuals import actual_for_line
from qorg.qorg.shared_cost_allocation.forecast import pending_shared_cost
from .currency_basis import line_rate
from qorg.qorg.finance_budget_grants.commitments import commitment_snapshot
from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled


def _candidate_parents(doctype, parenttype, parentfield, names, fields):
    if not frappe.db.exists("DocType", doctype):
        return set()
    meta = frappe.get_meta(doctype)
    result = set()
    for field in fields:
        if meta.has_field(field):
            result.update(frappe.get_all(doctype, filters={
                "parenttype": parenttype, "parentfield": parentfield,
                field: ["in", sorted(names)],
            }, pluck="parent"))
    return result


def _claim_amounts(doc, company_currency):
    """Use the same allocation proportions as the Expense Claim GL adapter."""
    distributed = defaultdict(list)
    if company_gate_enabled(doc, "enable_transaction_cost_distribution"):
        for target in doc.get("custom_cost_distributions") or []:
            distributed[target.source_row].append(target)
    rate = 1 if doc.get("currency") in (None, "", company_currency) else flt(doc.get("exchange_rate"))
    if rate <= 0:
        frappe.throw(_("Expense Claim requires a positive exchange rate."))
    approved = doc.get("approval_status") == "Approved"
    for row in doc.get("expenses") or []:
        field = "base_sanctioned_amount" if approved else "base_amount"
        amount = row.get(field)
        if amount is None:
            amount = flt(row.get("sanctioned_amount" if approved else "amount")) * rate
        targets = distributed.get(row.name)
        if targets:
            total = sum(flt(t.allocated_amount) for t in targets)
            if total <= 0:
                frappe.throw(_("Expense Claim distribution requires a positive allocation total."))
            for target in targets:
                yield target.budget_line, flt(amount) * flt(target.allocated_amount) / total
        else:
            yield (row.get("budget_line") or row.get("custom_budget_line") or row.get("qorg_budget_line")
                   or doc.get("budget_line") or doc.get("custom_budget_line") or doc.get("qorg_budget_line")), flt(amount)


def _pending_claims(company, names, currency, from_date=None, to_date=None):
    if not frappe.db.exists("DocType", "Expense Claim"):
        return 0
    candidates = _candidate_parents("Expense Claim Detail", "Expense Claim", "expenses", names,
                                    ("budget_line", "custom_budget_line", "qorg_budget_line"))
    candidates |= _candidate_parents("Cost Distribution Row", "Expense Claim", "custom_cost_distributions",
                                     names, ("budget_line",))
    for field in ("budget_line", "custom_budget_line", "qorg_budget_line"):
        if frappe.get_meta("Expense Claim").has_field(field):
            candidates.update(frappe.get_all("Expense Claim", filters={"company":company,
                "docstatus":0, field:["in", sorted(names)]}, pluck="name"))
    if not candidates:
        return 0
    filters = {"name":["in", sorted(candidates)], "company":company, "docstatus":0,
               "approval_status":["not in", ["Rejected", "Cancelled"]]}
    if from_date and to_date:
        filters["posting_date"] = ["between", [from_date, to_date]]
    claims = frappe.get_all("Expense Claim", filters=filters, pluck="name")
    return sum(amount for name in claims for line, amount in _claim_amounts(
        frappe.get_doc("Expense Claim", name), currency) if line in names)


def _accrual_amounts(doc, currency):
    rate = 1 if doc.currency == currency else flt(doc.exchange_rate)
    if rate <= 0:
        frappe.throw(_("Service Allowance requires a positive exchange rate."))
    for row in doc.lines:
        if not row.include:
            continue
        if row.allocation_treatment == "Split Distribution":
            for target in doc.cost_distributions:
                if target.source_row == row.name:
                    yield target.budget_line, flt(target.allocated_amount) * rate
        else:
            yield row.budget_line, flt(row.net_payable) * rate


def _pending_accruals(company, names, currency, from_date=None, to_date=None):
    if not frappe.db.exists("DocType", "Service Allowance Accrual"):
        return 0
    candidates = _candidate_parents("Service Allowance Line", "Service Allowance Accrual", "lines",
                                    names, ("budget_line",))
    candidates |= _candidate_parents("Cost Distribution Row", "Service Allowance Accrual", "cost_distributions",
                                     names, ("budget_line",))
    if not candidates:
        return 0
    total = 0
    filters = {"company":company, "docstatus":1, "name":["in", sorted(candidates)]}
    if from_date and to_date:
        filters["posting_date"] = ["between", [from_date, to_date]]
    for name in frappe.get_all("Service Allowance Accrual", filters=filters, pluck="name"):
        doc = frappe.get_doc("Service Allowance Accrual", name)
        if doc.journal_entry and frappe.db.get_value("Journal Entry", doc.journal_entry, "docstatus") == 1:
            continue
        total += sum(amount for line, amount in _accrual_amounts(doc, currency) if line in names)
    return total


def pending_document_estimates(company, names, currency, from_date=None, to_date=None):
    """Unposted expected expenses in company currency, optionally by posting date.

    Kept separate from the submitted commitment ledger: budget transfers protect
    the expected balance, but ordinary purchase commitment policy is unchanged.
    """
    return (_pending_claims(company, names, currency, from_date, to_date)
            + _pending_accruals(company, names, currency, from_date, to_date))


POSITION_FIELDS = {
    "approved_budget": "position_approved_budget",
    "posted_actual": "position_posted_actual",
    "open_commitment": "position_open_commitment",
    "receipt_gl_coverage":"position_receipt_gl_coverage",
    "pending_expense_claims": "position_pending_claims",
    "pending_service_accruals": "position_pending_accruals",
    "pending_shared_costs": "position_pending_shared_costs",
    "expected_additional": "position_expected_additional",
    "remaining_after_actual": "position_remaining_actual",
    "available_after_expected": "position_available_expected",
}


def calculate_leaf_position(line, company, currency):
    """Canonical calculation for both the persisted snapshot and authorized API."""
    names = {line.name}
    budget = flt(line.line_cost) * line_rate(line, currency) if line.status == "Approved" else 0.0
    actual = actual_for_line(company, line.name, "1900-01-01", "9999-12-31", line.recognition_basis)
    snapshot = commitment_snapshot(project=line.project, budget_line=line.name, company=company, currency=currency)
    committed = flt(snapshot.get("open_commitment"))
    claims = _pending_claims(company, names, currency)
    accruals = _pending_accruals(company, names, currency)
    shared = pending_shared_cost(company, line.name)
    expected = committed + claims + accruals + shared
    return {"currency":currency, "approved_budget":budget, "posted_actual":actual,
            "open_commitment":committed, "receipt_gl_coverage":flt(snapshot.get("receipt_gl_coverage")), "pending_expense_claims":claims, "pending_service_accruals":accruals, "pending_shared_costs":shared,
            "expected_additional":expected, "remaining_after_actual":budget-actual,
            "available_after_expected":budget-actual-expected, "calculated_on":now()}


@frappe.whitelist(methods=["GET", "POST"])
def get_budget_position(budget_line):
    root = frappe.get_doc("Budget Line", budget_line)
    root.check_permission("read")
    company = frappe.db.get_value("Project", root.project, "company")
    currency = frappe.get_cached_value("Company", company, "default_currency")
    if not company or not currency:
        frappe.throw(_("Project Company and company currency are required."))
    names = {root.name}
    partial = False
    if root.is_group:
        filters = {"project": root.project, "is_group":0, "lft":[">", root.lft], "rgt":["<",root.rgt]}
        names = set(frappe.get_list("Budget Line", filters=filters, pluck="name", limit_page_length=0))
        partial = len(names) != frappe.db.count("Budget Line", filters)
    result = dict.fromkeys(POSITION_FIELDS, 0.0)
    for name in sorted(names):
        line = root if name == root.name else frappe.get_doc("Budget Line", name)
        if not line.has_permission("read"):
            partial = True
            continue
        # Keep a live read as the permission-aware verification path, including
        # within uncommitted transactions and while a refresh job is pending.
        position = calculate_leaf_position(line, company, currency)
        for key in POSITION_FIELDS:
            result[key] += flt(position[key])
    return {**result, "currency":currency, "partial":partial, "calculated_on":now()}
