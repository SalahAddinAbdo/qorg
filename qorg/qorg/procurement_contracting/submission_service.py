import json

import frappe
from frappe import _
from frappe.utils import now_datetime, get_datetime
from .settings import get_setting
from .bid_versions import ACTIVE

PROFILE_ALLOWED_STATUSES = {"Approved"}


def _manager():
    return frappe.session.user == "Administrator" or bool(
        {"System Manager", "Procurement Manager"} & set(frappe.get_roles())
    )


def open_notice(name, process_name=None, *, internal=False):
    """Use the name and process together. Never accept a private/closed notice."""
    if not internal and not get_setting("enable_procurement_portal", 1):
        frappe.throw(_("The procurement portal is disabled."))
    if not name:
        frappe.throw(_("A published procurement notice is required."))
    notice = frappe.get_doc("Procurement Notice", name)
    if notice.docstatus != 1 or (not notice.published and not internal) or (process_name and notice.procurement_process != process_name):
        frappe.throw(_("The procurement notice is unavailable or belongs to another process."))
    process = frappe.get_doc("Procurement Process", notice.procurement_process)
    if process.status != "Published or Invited":
        frappe.throw(_("This procurement process is not accepting submissions."))
    if not notice.deadline or now_datetime() >= get_datetime(notice.deadline):
        frappe.throw(_("Submission deadline has passed."))
    return notice


def _validate_revision(doc):
    """A revision must point to the latest submitted version of this supplier's bid."""
    old_name = doc.get("supersedes_submission")
    filters = {"procurement_process": doc.procurement_process, "supplier": doc.supplier,
               "docstatus": ["<", 2], "name": ["!=", doc.name or ""]}
    # The parent row serializes competing draft/submit operations.
    frappe.db.get_value("Procurement Process", doc.procurement_process, "name", for_update=True)
    if old_name:
        if not get_setting("allow_submission_update_before_deadline", 1):
            frappe.throw(_("Bid revisions are disabled."))
        old = frappe.get_doc("Procurement Submission", old_name)
        if (old.docstatus != 1 or old.supplier != doc.supplier or
                old.procurement_process != doc.procurement_process or
                old.procurement_notice != doc.procurement_notice or
                old.supplier_registration != doc.supplier_registration or
                old.submission_status not in ACTIVE or
                (old.owner != frappe.session.user and not _manager())):
            frappe.throw(_("The previous bid is not an eligible revision source."))
        child = frappe.db.get_value("Procurement Submission",
                    {**filters, "supersedes_submission": old_name}, "name", for_update=True)
        if child:
            frappe.throw(_("A revision of this bid already exists. Open that revision instead."))
        doc.submission_version = (old.submission_version or 1) + 1
    else:
        if frappe.db.get_value("Procurement Submission", filters, "name", for_update=True):
            frappe.throw(_("A bid already exists for this supplier. Use the bid revision action."))
        doc.submission_version = 1


def validate_submission(doc, method=None):
    # Both Web Form and Desk saves use the same authoritative validation.
    old = None if doc.is_new() else (doc.get_doc_before_save() or frappe.get_doc(doc.doctype, doc.name))
    if old and old.docstatus == 1:
        frappe.throw(_("Submitted bids cannot be edited. Create a new version before the deadline."))
    if old and old.submission_status == "Withdrawn":
        frappe.throw(_("A withdrawn bid cannot be edited."))
    if old and any(old.get(key) != doc.get(key) for key in
                   ("procurement_process", "procurement_notice", "supplier_registration", "supersedes_submission")):
        frappe.throw(_("The procurement opportunity, profile and revision source cannot be changed."))
    open_notice(doc.procurement_notice, doc.procurement_process, internal=_manager())
    if not doc.supplier_registration:
        frappe.throw(_("An approved supplier profile is required before submitting a bid."))
    profile = frappe.get_doc("Supplier Registration", doc.supplier_registration)
    if profile.owner != frappe.session.user and not _manager():
        frappe.throw(_("The supplier profile does not belong to the current portal user."), frappe.PermissionError)
    if profile.docstatus != 1 or profile.registration_status not in PROFILE_ALLOWED_STATUSES or not profile.supplier:
        frappe.throw(_("The supplier profile must be approved and linked to a Supplier before bid submission."))
    if profile.review_expiry_date and get_datetime(profile.review_expiry_date).date() < now_datetime().date():
        frappe.throw(_("The supplier profile review has expired."))
    if profile.profile_locked == 0 and get_setting("lock_profile_after_approval"):
        frappe.throw(_("The approved supplier profile must be locked before bid submission."))
    if not doc.profile_current_confirmation:
        frappe.throw(_("Confirm that the supplier profile is complete and up to date for this submission."))
    if doc.supplier and doc.supplier != profile.supplier:
        frappe.throw(_("The bid Supplier must match the approved supplier profile."))
    doc.supplier = profile.supplier
    _validate_revision(doc)
    # Server-derived fields; a draft is not an official submitted offer.
    doc.submission_status = "Submitted" if doc.docstatus == 1 else "Draft"
    doc.submitted_at = now_datetime() if doc.docstatus == 1 else None
    doc.technical_opened = 0
    doc.financial_opened = 0
    doc.withdrawn_on = None
    doc.withdrawal_reason = None
    doc.profile_confirmation_on = now_datetime()
    doc.profile_snapshot = json.dumps({
        "registration": profile.name, "supplier": profile.supplier,
        "legal_name": profile.legal_name, "status": profile.registration_status,
        "review_expiry_date": profile.review_expiry_date,
        "confirmed_by": frappe.session.user, "confirmed_on": str(doc.profile_confirmation_on)
    }, sort_keys=True, default=str)
    if doc.docstatus == 1:
        if not doc.declaration or not doc.technical_proposal or not doc.financial_proposal:
            frappe.throw(_("Both proposals and the declaration are required before submission."))
        if doc.technical_proposal == doc.financial_proposal:
            frappe.throw(_("Technical and financial proposals must be separate files."))
    from .private_files import validate_bid_files
    validate_bid_files(doc)


def withdraw_submission(name, reason=None):
    doc = frappe.get_doc("Procurement Submission", name)
    if doc.owner != frappe.session.user and not _manager():
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    frappe.db.get_value("Procurement Process", doc.procurement_process, "name", for_update=True)
    doc.reload()
    open_notice(doc.procurement_notice, doc.procurement_process, internal=_manager())
    if doc.docstatus != 1 or doc.submission_status not in ACTIVE:
        frappe.throw(_("Only a live submitted bid can be withdrawn."))
    if frappe.db.get_value("Procurement Submission", {"supersedes_submission": doc.name, "docstatus": 1}, "name", for_update=True):
        frappe.throw(_("Withdraw the latest submitted revision instead."))
    if not str(reason or "").strip():
        frappe.throw(_("Withdrawal reason is required."))
    doc.db_set({"submission_status": "Withdrawn", "withdrawal_reason": reason, "withdrawn_on": now_datetime()})
    return True
