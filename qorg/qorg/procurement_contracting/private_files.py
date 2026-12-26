import frappe
from frappe import _
from .permissions import _assigned, _is_manager, FINANCIAL_STATES


def validate_bid_files(doc):
    for field in ("technical_proposal", "financial_proposal", "bid_security"):
        url = doc.get(field)
        if not url:
            continue
        if not url.startswith("/private/files/"):
            frappe.throw(_("Bid attachments must be private files."))
        records = frappe.get_all("File", filters={"file_url": url, "is_private": 1},
                                 fields=["owner", "attached_to_doctype", "attached_to_name"])
        if not any((row.owner == doc.owner or
                    (row.attached_to_doctype == doc.doctype and row.attached_to_name == doc.name))
                   for row in records):
            frappe.throw(_("Bid attachment does not belong to this submission or its owner."), frappe.PermissionError)


def _can_open(submission, file_url, user):
    if user == "Guest":
        return False
    if submission.owner == user:
        return True
    if user == "Administrator":
        return True
    process = frappe.get_doc("Procurement Process", submission.procurement_process)
    if file_url == submission.financial_proposal:
        allowed_states = FINANCIAL_STATES if process.two_envelope else (*FINANCIAL_STATES, "Opening Completed")
        if process.status not in allowed_states:
            return False
        return _is_manager(user) or _assigned(process.name, "financial_committee", user)
    if file_url in (submission.technical_proposal, submission.bid_security):
        if process.status in ("Draft Setup", "Setup Approved", "Published or Invited", "Submission Closed"):
            return False
        return _is_manager(user) or _assigned(process.name, "technical_committee", user) or _assigned(process.name, "opening_committee", user)
    return _is_manager(user)


def assert_financial_file_access(file_url, procurement_submission, user=None):
    user = user or frappe.session.user
    submission = frappe.get_doc("Procurement Submission", procurement_submission)
    if not _can_open(submission, file_url, user):
        frappe.throw(_("Proposal access is not permitted at this stage."), frappe.PermissionError)
    return True


def has_file_permission(file_doc, user=None):
    user = user or frappe.session.user
    if file_doc.attached_to_doctype != "Procurement Submission" or not file_doc.attached_to_name:
        return None
    submission = frappe.get_doc("Procurement Submission", file_doc.attached_to_name)
    return bool(_can_open(submission, file_doc.file_url, user))


def validate_bid_attachment(doc, method=None):
    old = doc.get_doc_before_save()
    if old and old.attached_to_doctype == "Procurement Submission" and (
            old.attached_to_doctype, old.attached_to_name) != (doc.attached_to_doctype, doc.attached_to_name):
        frappe.throw(_("Upload a new private bid attachment instead of moving an existing bid file."))
    if doc.get("attached_to_doctype") != "Procurement Submission":
        return
    if not doc.get("is_private") or (doc.get("file_url") and not doc.file_url.startswith("/private/files/")):
        frappe.throw(_("Procurement bid attachments must be uploaded as private files."))
