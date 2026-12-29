"""Read-only approved, unposted shared cost forecast in company currency."""
import frappe
from frappe.utils import flt
from collections import defaultdict


def pending_shared_cost(company, budget_line, from_date=None, to_date=None, exclude_run=None):
    if not frappe.db.exists("DocType", "Shared Cost Allocation Run"):
        return 0.0
    # Never treat an anticipated credit as available budget before posting.
    # A run without an active submitted journal is a forecast, not actual GL.
    filters = {"parenttype": "Shared Cost Allocation Run", "parentfield": "entries",
               "budget_line": budget_line}
    amounts = defaultdict(float)
    for row in frappe.get_all("Shared Cost Allocation Entry", filters=filters,
                              fields=["parent", "allocated_amount"]):
        amounts[row.parent] += max(flt(row.allocated_amount), 0)
    if not amounts:
        return 0.0
    filters = {"name": ["in", sorted(amounts)], "company": company, "docstatus": 1,
               "run_status": ["in", ["Approved", "Journal Draft Created"]]}
    if from_date and to_date:
        filters["posting_date"] = ["between", [from_date, to_date]]
    total = 0.0
    for run in frappe.get_all("Shared Cost Allocation Run", filters=filters,
                              fields=["name", "journal_entry"]):
        if run.name == exclude_run:
            continue
        if run.journal_entry and frappe.db.get_value("Journal Entry", run.journal_entry, "docstatus") == 1:
            continue
        total += amounts[run.name]
    return total
