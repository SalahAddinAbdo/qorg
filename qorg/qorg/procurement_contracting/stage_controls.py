"""Document-backed gates for the managed procurement status transitions."""
import frappe
from frappe import _
from frappe.utils import get_datetime, now_datetime
from .bid_versions import load_effective

STAGES = ("Draft Setup", "Setup Approved", "Published or Invited", "Submission Closed",
          "Opening Completed", "Technical Evaluation Approved", "Financial Evaluation Approved",
          "Combined Evaluation Completed", "Award Approved", "Closed")


def _rows(doctype, process, fields):
    return frappe.get_all(doctype, filters={"procurement_process": process, "docstatus": 1}, fields=fields)


def _one_by_bid(doctype, process, fields):
    result = {}
    for row in _rows(doctype, process, ["submission", *fields]):
        if row.submission in result:
            frappe.throw(_("Duplicate submitted {0} for a bid.").format(doctype))
        result[row.submission] = row
    return result


def approved_award(process_name):
    rows = frappe.get_all("Award Decision", filters={"procurement_process":process_name,
                          "docstatus":1, "decision":"Approved"},
                          fields=["name", "awarded_supplier", "awarded_amount"], limit_page_length=2)
    if len(rows) != 1:
        frappe.throw(_("Exactly one submitted approved Award Decision is required."))
    return rows[0]


def validate_process_progress(doc):
    old = doc.get_doc_before_save()
    if not old:
        if doc.status not in ("Draft Setup", None, ""):
            frappe.throw(_("A new procurement process must start in Draft Setup."))
        return
    if old.status == doc.status:
        return
    if old.status not in STAGES or doc.status not in STAGES or STAGES.index(doc.status) != STAGES.index(old.status)+1:
        frappe.throw(_("Procurement stages must be completed in sequence."))
    # Serialize stage changes and bid submission/withdrawal with the same parent lock.
    frappe.db.get_value("Procurement Process", doc.name, "name", for_update=True)
    method = frappe.get_doc("Procurement Method", doc.procurement_method)
    if doc.status == "Setup Approved":
        if method.docstatus != 1 or method.disabled:
            frappe.throw(_("Select an active submitted procurement method."))
        if not method.requires_procurement_process:
            frappe.throw(_("This procurement method does not require a managed Procurement Process."))
        if doc.get("material_request"):
            from .material_request import resolve_material_request_project
            request = frappe.get_doc("Material Request", doc.material_request)
            if (request.docstatus != 1 or request.material_request_type != "Purchase"
                    or request.get("status") == "Stopped"
                    or request.get("custom_procurement_next_action") != "Create Procurement Process"):
                frappe.throw(_("The linked Material Request is not eligible for a Procurement Process."))
            if (request.company != doc.company or request.get("custom_procurement_method") != doc.procurement_method
                    or resolve_material_request_project(request) != (doc.get("project") or None)):
                frappe.throw(_("Procurement Process company, method and project must match the linked Material Request."))
        from .process_engine import validate_approval_setup
        validate_approval_setup(doc, method)
        return
    if doc.status == "Published or Invited":
        if method.requires_public_notice and not _rows("Procurement Notice", doc.name, ["published"]):
            frappe.throw(_("Submit the Procurement Notice before publication."))
        if method.requires_public_notice and not any(r.published for r in _rows("Procurement Notice", doc.name, ["published"])):
            frappe.throw(_("Publish the Procurement Notice before continuing."))
        return
    if doc.status == "Submission Closed":
        deadlines = [r.deadline for r in _rows("Procurement Notice", doc.name, ["deadline","published"]) if r.published and r.deadline]
        if doc.submission_deadline:
            deadlines.append(doc.submission_deadline)
        if deadlines and max(get_datetime(x) for x in deadlines) > now_datetime():
            frappe.throw(_("The submission deadline has not passed."))
        bids = load_effective(doc.name)
        if len(bids) < int(method.default_minimum_quotations or 0):
            frappe.throw(_("The procurement method's minimum quotations have not been met."))
        return
    if doc.status == "Opening Completed":
        if method.requires_opening_committee and not any(r.quorum_met and r.committee == doc.opening_committee for r in
                   _rows("Procurement Bid Opening", doc.name, ["quorum_met","committee"])):
            frappe.throw(_("Submit the bid opening minutes with the assigned committee and quorum."))
        return
    if doc.status in ("Technical Evaluation Approved","Financial Evaluation Approved"):
        bids = load_effective(doc.name)
        prelim = _one_by_bid("Bid Precheck", doc.name, ["result"])
        responsive = []
        for bid in bids:
            check = prelim.get(bid["name"])
            if not check or check.result not in ("Responsive", "Non-Responsive", "Disqualified"):
                frappe.throw(_("Complete the preliminary checks for all effective bids."))
            if check.result == "Responsive":
                responsive.append(bid["name"])
        if method.requires_technical_evaluation:
            tech = _one_by_bid("Technical Evaluation", doc.name, ["result"])
            if any(name not in tech or tech[name].result not in ("Passed","Failed") for name in responsive):
                frappe.throw(_("Submit all required technical evaluations before approval."))
            responsive = [name for name in responsive if tech[name].result == "Passed"]
        if doc.status == "Financial Evaluation Approved" and method.requires_financial_evaluation:
            fin = _one_by_bid("Financial Evaluation", doc.name, ["evaluated_price","currency"])
            if any(name not in fin or fin[name].evaluated_price <= 0 or fin[name].currency != doc.currency for name in responsive):
                frappe.throw(_("Submit all required financial evaluations in the process currency."))
        return
    if doc.status == "Combined Evaluation Completed":
        if len(_rows("Evaluation Summary", doc.name, ["name"])) != 1:
            frappe.throw(_("Exactly one submitted Evaluation Summary is required."))
        return
    if doc.status in ("Award Approved","Closed"):
        approved_award(doc.name)
