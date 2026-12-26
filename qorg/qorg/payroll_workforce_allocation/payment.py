import frappe
from .liabilities import validate_payment_dimensions
from .events import update_source_status


def _reference_journals(doc):
    return {x.reference_name for x in (doc.references or []) if x.reference_doctype == "Journal Entry" and x.reference_name}


def _related_runs(doc):
    journals = _reference_journals(doc)
    if not journals:
        return []
    names = set(frappe.get_all("Payroll Allocation Run", filters={"journal_entry": ["in", list(journals)], "docstatus": 1}, pluck="name", limit_page_length=0))
    names.update(frappe.get_all("Payroll Allocation Run", filters={"source_accrual_journal_entry": ["in", list(journals)], "docstatus": 1}, pluck="name", limit_page_length=0))
    return sorted(names)


def validate_payment_entry(doc, method=None):
    validate_payment_dimensions(doc, method)


def payment_entry_on_submit(doc, method=None):
    validate_payment_dimensions(doc, method)
    _touch_runs(doc, "Pending")


def payment_entry_on_cancel(doc, method=None):
    _touch_runs(doc, "Pending")


def _touch_runs(doc, status):
    for run in _related_runs(doc):
        state=frappe.db.get_value("Payroll Allocation Run",run,"status",for_update=True)
        if state not in ("Posted","Reconciled","Closed"):continue
        frappe.db.set_value("Payroll Allocation Run", run, {"status":"Posted","closed_by":None,"closed_on":None,"payment_reconciliation_status": status, "reconciliation_status": "Pending"}, update_modified=False)
        update_source_status(frappe.get_doc("Payroll Allocation Run",run),"Posted")
