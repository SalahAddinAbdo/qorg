import frappe
from frappe import _

def validate_generated_journal(doc, method=None):
    meta=frappe.get_meta("Journal Entry")
    source_type=doc.get("custom_qorg_source_doctype") if meta.has_field("custom_qorg_source_doctype") else None
    source_name=doc.get("custom_qorg_source_name") if meta.has_field("custom_qorg_source_name") else None
    source_hash=doc.get("custom_qorg_source_hash") if meta.has_field("custom_qorg_source_hash") else None
    if source_type != "Service Allowance Accrual" or not source_name:
        if int(doc.docstatus)==1 and doc.name and frappe.db.exists("Service Allowance Accrual",{"journal_entry":doc.name,"docstatus":1}):
            frappe.throw(_("Restore the linked accrual reference before submitting this journal."))
        return
    source=frappe.get_doc(source_type,source_name)
    if source.docstatus != 1 or source.company != doc.company:
        frappe.throw(_("Journal Entry requires the submitted accrual in the same Company."))
    if int(doc.docstatus)==1 and source.journal_entry != doc.name:
        frappe.throw(_("Only the linked generated Journal Entry may be submitted for this accrual."))
    current=source.get_source_hash()
    if source_hash != current: frappe.throw(_("The source accrual changed after this Journal Entry was generated. Regenerate the draft entry before submission."))
    # Old drafts generated before budget dimensions were propagated must not
    # silently post without those dimensions. Validate submitted debit coverage.
    if int(doc.docstatus) == 1:
        from collections import defaultdict
        from frappe.utils import flt, getdate
        if getdate(doc.posting_date) != getdate(source.posting_date) or doc.voucher_type != "Journal Entry":
            frappe.throw(_("Journal Entry date or type differs from the approved accrual."))
        currency = frappe.get_cached_value("Company", source.company, "default_currency")
        rate = 1 if source.currency == currency else flt(source.exchange_rate)
        if rate <= 0:
            frappe.throw(_("A positive accrual exchange rate is required."))
        expected = defaultdict(float)
        actual = defaultdict(float)
        expected_accounts = defaultdict(float)
        actual_accounts = defaultdict(float)
        for row in source.lines:
            if not row.include:
                continue
            targets = [t for t in source.cost_distributions if t.source_row == row.name] if row.allocation_treatment == "Split Distribution" else [row]
            amount = flt(row.net_payable) * rate
            party_type = "Supplier" if row.supplier else "Employee" if row.employee else ""
            party = row.supplier or row.employee or ""
            if amount:
                expected_accounts[("Credit", row.payable_account, party_type, party)] += amount
            for target in targets:
                amount = flt(target.allocated_amount if row.allocation_treatment == "Split Distribution" else row.net_payable) * rate
                if amount:
                    expected_accounts[("Debit", row.expense_account, "", "")] += amount
                if target.budget_line and amount:
                    expected[(row.expense_account, target.project, target.cost_center, target.budget_line)] += amount
        for row in doc.accounts:
            party_type, party = row.get("party_type") or "", row.get("party") or ""
            if flt(row.debit):
                actual_accounts[("Debit", row.account, party_type, party)] += flt(row.debit)
            if flt(row.credit):
                actual_accounts[("Credit", row.account, party_type, party)] += flt(row.credit)
        precision = doc.accounts[0].precision("debit") if doc.accounts else 2
        tolerance = max(1, len(doc.accounts)) * 10 ** -(precision if precision is not None else 2)
        if set(expected_accounts) != set(actual_accounts) or any(abs(amount-actual_accounts[key]) > tolerance for key,amount in expected_accounts.items()):
            frappe.throw(_("Journal Entry accounts, payees or amounts differ from the approved accrual. Delete and regenerate the draft before submission."))
        for row in doc.accounts:
            if row.get("budget_line") and (flt(row.debit) or flt(row.credit)):
                actual[(row.account, row.project, row.cost_center, row.budget_line)] += flt(row.debit) - flt(row.credit)
        if set(expected) != set(actual) or any(abs(amount - actual[key]) > tolerance for key, amount in expected.items()):
            frappe.throw(_("Budget Line allocation on the Journal Entry differs from the source accrual. Delete and regenerate the draft before submission."))


def on_submit_generated_journal(doc, method=None):
    if doc.get("custom_qorg_source_doctype") == "Service Allowance Accrual" and doc.get("custom_qorg_source_name"):
        frappe.db.set_value("Service Allowance Accrual",doc.custom_qorg_source_name,{"operational_status":"Posted"},update_modified=False)
    run=frappe.db.get_value("Shared Cost Allocation Run",{"journal_entry":doc.name},"name")
    if run: frappe.db.set_value("Shared Cost Allocation Run",run,{"run_status":"Posted","reconciliation_status":"Matched"},update_modified=False)
    reversal_run=frappe.db.get_value("Shared Cost Allocation Run",{"reversal_journal_entry":doc.name},"name")
    if reversal_run: frappe.db.set_value("Shared Cost Allocation Run",reversal_run,{"run_status":"Reversed","reconciliation_status":"Reversed"},update_modified=False)

def on_cancel_generated_journal(doc, method=None):
    if doc.get("custom_qorg_source_doctype") == "Service Allowance Accrual" and doc.get("custom_qorg_source_name"):
        _clear_accrual_journal(doc)
    run=frappe.db.get_value("Shared Cost Allocation Run",{"journal_entry":doc.name},"name")
    if run: frappe.db.set_value("Shared Cost Allocation Run",run,{"run_status":"Approved","reconciliation_status":"Pending"},update_modified=False)
    reversal_run=frappe.db.get_value("Shared Cost Allocation Run",{"reversal_journal_entry":doc.name},"name")
    if reversal_run: frappe.db.set_value("Shared Cost Allocation Run",reversal_run,{"run_status":"Posted","reconciliation_status":"Matched"},update_modified=False)


def _clear_accrual_journal(doc):
    if doc.get("custom_qorg_source_doctype") != "Service Allowance Accrual" or not doc.get("custom_qorg_source_name"):
        return
    name = doc.custom_qorg_source_name
    frappe.db.get_value("Service Allowance Accrual", name, "name", for_update=True)
    if frappe.db.get_value("Service Allowance Accrual",name,"journal_entry") == doc.name:
        frappe.db.set_value("Service Allowance Accrual",name,{"operational_status":"Approved","journal_entry":None},update_modified=False)

def on_trash_generated_journal(doc, method=None):
    if int(doc.docstatus)==0:
        _clear_accrual_journal(doc)
