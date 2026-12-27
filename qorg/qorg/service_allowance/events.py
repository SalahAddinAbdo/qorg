import frappe
from frappe import _

def validate_generated_journal(doc, method=None):
    meta=frappe.get_meta("Journal Entry")
    source_type=doc.get("custom_qorg_source_doctype") if meta.has_field("custom_qorg_source_doctype") else None
    source_name=doc.get("custom_qorg_source_name") if meta.has_field("custom_qorg_source_name") else None
    source_hash=doc.get("custom_qorg_source_hash") if meta.has_field("custom_qorg_source_hash") else None
    if source_type != "Service Allowance Accrual" or not source_name:return
    source=frappe.get_doc(source_type,source_name)
    if source.docstatus != 1 or source.company != doc.company:
        frappe.throw(_("Journal Entry requires the submitted accrual in the same Company."))
    if int(doc.docstatus)==1 and source.journal_entry != doc.name:
        frappe.throw(_("Only the linked generated Journal Entry may be submitted for this accrual."))
    current=source.get_source_hash()
    if source_hash != current: frappe.throw(_("The source accrual changed after this Journal Entry was generated. Regenerate the draft entry before submission."))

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
