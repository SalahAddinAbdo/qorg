from __future__ import annotations

from collections import defaultdict
from math import isfinite

import frappe
from frappe import _
from frappe.utils import flt, now_datetime
from .actuals import get_posted_actual
from .commitments import get_open_commitments
from .currency import currency_precision, quantize
from qorg.qorg.finance_period_control.actuals import actual_for_line
from qorg.qorg.finance_period_control.currency_basis import line_rate
from qorg.qorg.finance_period_control.period_balances import open_commitment_for_period

APPROVED_DONOR_STATUSES = ("Approved", "Approved with Conditions")


def is_budget_transfer(doc):
    return bool(doc.get("budget_transfer_required") or doc.get("budget_transfer_rows"))


def _rows(doc):
    return doc.get("budget_transfer_rows") or []


def _transferred_out(line):
    return flt(frappe.db.sql("""
        select coalesce(sum(r.transfer_amount), 0)
        from `tabBudget Transfer Audit Row` r
        inner join `tabBudget Transfer Audit` a on a.name=r.parent
        where r.source_budget_line=%s and ifnull(a.reversed_on, '')=''
    """, line)[0][0])


def _allocations(line):
    rows = {}
    for row in line.get("period_allocations") or []:
        if row.budget_period in rows or row.get("currency") != line.currency:
            frappe.throw(_("Review the period allocations for {0} before transferring.").format(line.name))
        rows[row.budget_period] = row
    if abs(sum(flt(r.allocated_amount) for r in rows.values()) - flt(line.line_cost)) > 0.000001:
        frappe.throw(_("Budget Line {0} does not reconcile to its period allocations.").format(line.name))
    return rows


def _plan(doc, lock=False):
    """Build one aggregate plan, without writing any budget or audit record."""
    rows = _rows(doc)
    if not rows:
        frappe.throw(_("Budget Transfer Rows are required."))
    if any(r.get("field_name") for r in doc.get("affected_items") or []):
        frappe.throw(_("Use a separate Change Request for automated non-budget field changes."))
    names = set()
    for row in rows:
        if not row.source_budget_line or not row.target_budget_line or row.source_budget_line == row.target_budget_line:
            frappe.throw(_("Source and target Budget Lines must be different."))
        names.update((row.source_budget_line, row.target_budget_line))
    if lock:
        frappe.db.get_value("Project", doc.project, "name", for_update=True)
        for name in sorted(names):
            frappe.db.get_value("Budget Line", name, "name", for_update=True)
    company = frappe.db.get_value("Project", doc.project, "company")
    base = frappe.get_cached_value("Company", company, "default_currency")
    lines = {name: frappe.get_doc("Budget Line", name, for_update=lock) for name in sorted(names)}
    for line in lines.values():
        line.check_permission("read")
        if line.project != doc.project or line.is_group or line.status != "Approved":
            frappe.throw(_("Both Budget Lines must be approved leaf lines of this Project."))
        if not line.get("allow_budget_transfer"):
            frappe.throw(_("Budget transfers are disabled for Budget Line {0}.").format(line.name))
        if not line.currency:
            frappe.throw(_("Budget Line currency is required."))
    currencies = {line.currency for line in lines.values()}
    agreements = {line.get("funding_agreement") or None for line in lines.values()}
    donors = {line.get("source_donor") or None for line in lines.values()}
    if len(currencies) != 1 or len(agreements) != 1 or len(donors) != 1:
        frappe.throw(_("A transfer must use one currency, Funding Agreement and donor."))
    currency = next(iter(currencies))
    agreement = next(iter(agreements))
    if doc.get("funding_agreement") and doc.funding_agreement != agreement:
        frappe.throw(_("Transfer Budget Lines must match the selected Funding Agreement."))
    if agreement:
        ag = frappe.get_doc("Funding Agreement", agreement)
        if ag.docstatus != 1 or ag.project != doc.project or ag.company != company or ag.status in ("Closed", "Cancelled"):
            frappe.throw(_("A submitted, non-closed Funding Agreement of this Project is required."))
    else:
        ag = None
    precision = currency_precision(currency, company)
    rnd = lambda value: quantize(value, precision)
    allocations = {name: _allocations(line) for name, line in lines.items()}
    periods = {}
    selected_periods = set()
    for row in rows:
        common = set(allocations[row.source_budget_line]) & set(allocations[row.target_budget_line])
        if not row.get("budget_period") and len(common) == 1:
            row.budget_period = next(iter(common))
        if row.get("budget_period"):
            selected_periods.add(row.budget_period)
    if lock:
        for period in sorted(selected_periods):
            frappe.db.get_value("Budget Period", period, "name", for_update=True)
    seen = set()
    outgoing = defaultdict(float)
    period_out = defaultdict(float)
    running = {name: flt(line.line_cost) for name, line in lines.items()}
    deltas = defaultdict(float)
    total = 0
    donor_required = bool(doc.get("donor_approval_required"))
    for row in rows:
        source, target = lines[row.source_budget_line], lines[row.target_budget_line]
        period = row.get("budget_period")
        if not period:
            common = set(allocations[source.name]) & set(allocations[target.name])
            if len(common) != 1:
                frappe.throw(_("Select a Budget Period allocated to both Budget Lines."))
            period = next(iter(common))
        if period not in allocations[source.name] or period not in allocations[target.name]:
            frappe.throw(_("Both Budget Lines must already have an allocation for the selected Budget Period (zero is allowed)."))
        if period not in periods:
            periods[period] = frappe.get_doc("Budget Period", period, for_update=lock)
        p = periods[period]
        if p.company != company or p.status != "Open":
            frappe.throw(_("Select an Open Budget Period belonging to the Project Company."))
        if abs(line_rate(source, base) - line_rate(target, base)) > 0.000000001:
            frappe.throw(_("Budget Lines must have the same approved exchange rate for a transfer."))
        key = (source.name, target.name, period)
        if key in seen:
            frappe.throw(_("Duplicate budget transfer pair in the same period."))
        seen.add(key)
        amount = flt(row.transfer_amount)
        if not isfinite(amount) or amount <= 0 or rnd(amount) != amount:
            frappe.throw(_("Transfer Amount must be positive and respect the currency precision."))
        outgoing[source.name] = rnd(outgoing[source.name] + amount)
        period_out[source.name, period] = rnd(period_out[source.name, period] + amount)
        deltas[source.name, period] = rnd(deltas[source.name, period] - amount)
        deltas[target.name, period] = rnd(deltas[target.name, period] + amount)
        original = flt(source.get("original_approved_amount"))
        cumulative = _transferred_out(source.name) + outgoing[source.name]
        limit = flt(source.flexibility_percent if source.get("flexibility_percent") is not None else 10)
        if not 0 <= limit <= 100:
            frappe.throw(_("Budget flexibility must be between 0 and 100%."))
        percent = 100 * cumulative / original if original > 0 else 100
        row.budget_period = period
        row.currency = currency
        row.source_previous_amount = running[source.name]
        row.target_previous_amount = running[target.name]
        running[source.name] = rnd(running[source.name] - amount)
        running[target.name] = rnd(running[target.name] + amount)
        row.source_new_amount = running[source.name]
        row.target_new_amount = running[target.name]
        row.flexibility_percent = limit
        row.transfer_percent = percent
        row.exceeds_flexibility = int(original <= 0 or percent > limit)
        donor_required = donor_required or bool(row.exceeds_flexibility)
        total = rnd(total + amount)

    from qorg.qorg.shared_cost_allocation.forecast import pending_shared_cost
    from qorg.qorg.finance_period_control.budget_position import pending_document_estimates
    # Protect the same expected outgoings displayed in Budget Line. These
    # remain estimates, separate from accounting and submitted commitments.
    # Incoming transfers cannot finance outgoing transfers in the same request.
    # Compare both the full line and each affected period in the line currency.
    for name, amount in outgoing.items():
        line = lines[name]
        actual = get_posted_actual(project=doc.project, budget_line=name, company=company, to_date="9999-12-31")
        commitment = get_open_commitments(project=doc.project, budget_line=name, company=company, currency=currency).get("open_commitment", 0)
        rate = line_rate(line, base)
        shared = pending_shared_cost(company, name) / rate
        estimates = pending_document_estimates(company, {name}, base) / rate
        if amount > rnd(flt(line.line_cost) - actual - commitment - shared - estimates):
            frappe.throw(_("Transfer exceeds available balance for {0}.").format(name))
    for (name, period), amount in period_out.items():
        line, p = lines[name], periods[period]
        rate = line_rate(line, base)
        actual = actual_for_line(company, name, p.from_date, p.to_date)
        commitment = open_commitment_for_period(name, period, company)
        shared = pending_shared_cost(company, name, p.from_date, p.to_date)
        estimates = pending_document_estimates(company, {name}, base, p.from_date, p.to_date)
        available = rnd(flt(allocations[name][period].allocated_amount) - (actual + commitment + shared + estimates) / rate)
        if amount > available:
            frappe.throw(_("Transfer exceeds uncommitted balance for {0} in {1}.").format(name, period))
    doc.budget_transfer_required = 1
    doc.funding_agreement = agreement
    doc.budget_transfer_amount = total
    doc.donor_approval_required = int(donor_required)
    return lines, allocations, deltas, company, base, ag


def validate_budget_transfer(doc, method=None):
    if is_budget_transfer(doc) and not doc.get("change_applied"):
        _plan(doc)


def require_donor_authorization(doc):
    if doc.get("donor_approval_required") and (
        doc.get("donor_approval_status") not in APPROVED_DONOR_STATUSES
        or not (doc.get("donor_approval_reference") or doc.get("donor_reference") or doc.get("donor_approval_attachment"))
    ):
        frappe.throw(_("Donor approval and a verifiable approval reference or attachment are required."))


def apply_approved_budget_transfer(doc):
    """Only called by the native submitted Change Request implementation action."""
    if not is_budget_transfer(doc) or int(doc.docstatus) != 1 or doc.status != "Approved":
        frappe.throw(_("Submit the Budget Transfer Change Request before implementation."))
    if doc.get("change_applied") or frappe.db.exists("Budget Transfer Audit", {"project_change_request": doc.name}):
        frappe.throw(_("This Change Request has already been implemented or has a transfer audit."))
    lines, allocations, deltas, company, base, ag = _plan(doc, lock=True)
    require_donor_authorization(doc)
    # Keep the existing approved FX rate; no implicit revaluation during a transfer.
    from qorg.qorg.finance_period_control.budget_sync import mark_unsynced
    from qorg.qorg.finance_period_control.budget_refresh import mark_lines
    for (name, period), delta in sorted(deltas.items()):
        row = allocations[name][period]
        row.db_set("allocated_amount", quantize(flt(row.allocated_amount) + delta, currency_precision(lines[name].currency, company)))
    for name, line in lines.items():
        amount = quantize(sum(flt(r.allocated_amount) for r in allocations[name].values()), currency_precision(line.currency, company))
        base_amount = quantize(amount * line_rate(line, base), currency_precision(base, company))
        donor_currency = ag.agreement_currency if ag else line.currency
        if donor_currency == line.currency:
            donor_amount = amount
        else:
            rate = flt(ag.exchange_rate)
            if rate <= 0:
                frappe.throw(_("A valid approved Funding Agreement exchange rate is required."))
            donor_amount = quantize(base_amount / rate, currency_precision(donor_currency, company))
        line.db_set({"line_cost": amount, "allocation_total": amount, "current_approved_amount": amount,
                     "base_amount": base_amount, "donor_amount": donor_amount, "donor_currency": donor_currency})
        mark_unsynced(line)
    next(iter(lines.values()))._rollup_project_groups()
    mark_lines(lines)
    rows = [{**{field: item.get(field) for field in (
        "source_budget_line", "target_budget_line", "budget_period", "transfer_amount", "currency",
        "source_previous_amount", "source_new_amount", "target_previous_amount", "target_new_amount",
        "flexibility_percent", "transfer_percent")}, "exceeded_flexibility": item.exceeds_flexibility}
        for item in _rows(doc)]
    audit = frappe.get_doc({
        "doctype": "Budget Transfer Audit", "project_change_request": doc.name,
        "project": doc.project, "funding_agreement": doc.funding_agreement,
        "applied_on": now_datetime(), "applied_by": frappe.session.user,
        "total_transferred": doc.budget_transfer_amount, "currency": rows[0]["currency"],
        "donor_approval_required": doc.donor_approval_required, "donor_approval_status": doc.donor_approval_status,
        "donor_reference": doc.get("donor_approval_reference") or doc.get("donor_reference"),
        "rows": rows,
    }).insert(ignore_permissions=True)
    doc.db_set({"budget_transfer_applied_on": audit.applied_on, "budget_transfer_applied_by": frappe.session.user,
                 "budget_transfer_audit": audit.name, "budget_transfer_required": 1,
                 "budget_transfer_amount": doc.budget_transfer_amount, "funding_agreement": doc.funding_agreement,
                 "donor_approval_required": doc.donor_approval_required})
    # Persist refreshed audit-display fields without changing approved input values.
    for row in _rows(doc):
        row.db_set({field: row.get(field) for field in ("budget_period", "currency", "source_previous_amount",
            "source_new_amount", "target_previous_amount", "target_new_amount", "flexibility_percent",
            "transfer_percent", "exceeds_flexibility")})
def sync_funding_agreement_to_project(doc, method=None):
    """Synchronize an unambiguous funding row and its derived project totals."""
    if int(doc.docstatus) != 1 or not doc.get("project") or not doc.get("donor"):
        return
    project = frappe.get_doc("Project", doc.project, for_update=True)
    rows = project.get("custom_funding_sources") or []
    candidates = [row for row in rows if row.donor == doc.donor]
    exact = [row for row in candidates if row.funding_agreement == doc.name]
    unlinked = [row for row in candidates if not row.funding_agreement]
    matches = exact or (unlinked if len(candidates) == 1 else [])
    if len(matches) != 1:
        return
    from .project_funding import SYNC_FIELDS, hydrate_source_row, recalculate_project_funding
    if project.company != doc.company:
        frappe.throw(_("Funding Agreement {0} does not belong to Company {1}.").format(doc.name, project.company))
    previous = {row.name: {field: row.get(field) for field in SYNC_FIELDS} for row in rows}
    old_total = project.get("custom_approved_funding_amount")
    hydrate_source_row(matches[0], doc, project)
    recalculate_project_funding(project)
    changed = False
    for row in rows:
        values = {field: row.get(field) for field in SYNC_FIELDS if row.get(field) != previous[row.name][field]}
        if values:
            frappe.db.set_value("Project Funding Source", row.name, values, update_modified=False)
            changed = True
    if changed or old_total != project.custom_approved_funding_amount:
        # Change parent's modified timestamp too, so an already-open Project
        # cannot silently overwrite the synchronized child values.
        frappe.db.set_value("Project", project.name, "custom_approved_funding_amount", project.custom_approved_funding_amount)
