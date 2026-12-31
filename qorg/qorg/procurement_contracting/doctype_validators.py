import re
import frappe
from frappe import _
from frappe.utils import cint, flt, getdate
from .decimal_utils import require_exact_hundred
from .committee_engine import CommitteeMandate, CommitteeMember, validate_mandate
from .policy_engine import PolicyRule, validate_no_ambiguous_overlap


def validate_method(doc):
    weights=[flt(doc.default_technical_weight),flt(doc.default_financial_weight)]
    if any(weights): require_exact_hundred(weights,"default technical and financial weights")
    if doc.requires_two_envelope and not (doc.requires_technical_evaluation and doc.requires_financial_evaluation):
        frappe.throw(_("Two-envelope submission requires both technical and financial evaluation."))
    allows_direct_purchase_order = getattr(doc, "allows_direct_purchase_order", 0)
    requires_competition = getattr(doc, "requires_competition", 0)
    if allows_direct_purchase_order and requires_competition:
        frappe.throw(_("A method cannot allow direct Purchase Order and require competition simultaneously."))


def require_active_procurement_method(method, name):
    if not method or cint(method.get("docstatus")) != 1 or cint(method.get("disabled")):
        frappe.throw(_("Procurement Method {0} must be submitted and enabled before it can be used by an active rule.").format(name))


def validate_policy_rule(doc):
    if cint(doc.get("docstatus")) == 1 and not cint(doc.get("disabled")):
        method = frappe.db.get_value("Procurement Method", doc.procurement_method,
                                    ["docstatus", "disabled"], as_dict=True)
        require_active_procurement_method(method, doc.procurement_method)
    if flt(doc.maximum_amount) and flt(doc.maximum_amount)<flt(doc.minimum_amount):
        frappe.throw(_("Maximum amount cannot be lower than minimum amount."))
    if doc.effective_from and doc.effective_to and getdate(doc.effective_to)<getdate(doc.effective_from):
        frappe.throw(_("Effective To cannot precede Effective From."))
    current=PolicyRule(doc.name or "Current",doc.company,doc.currency,doc.procurement_type,doc.minimum_amount,doc.maximum_amount,doc.procurement_method,doc.priority or 0,doc.effective_from,doc.effective_to,doc.risk_level,doc.project,None,None,doc.emergency_only,doc.disabled,{})
    rows=[]
    for r in frappe.get_all("Procurement Policy Rule",filters={"name":["!=",doc.name or ""],"disabled":0,"docstatus":["<",2]},fields=["name","company","currency","procurement_type","minimum_amount","maximum_amount","procurement_method","priority","effective_from","effective_to","risk_level","project","emergency_only","disabled"]):
        rows.append(PolicyRule(r.name,r.company,r.currency,r.procurement_type,r.minimum_amount,r.maximum_amount,r.procurement_method,r.priority or 0,r.effective_from,r.effective_to,r.risk_level,r.project,None,None,r.emergency_only,r.disabled,{}))
    try: validate_no_ambiguous_overlap(rows+[current])
    except Exception as exc: frappe.throw(str(exc))


def validate_committee(doc):
    if getdate(doc.valid_to)<getdate(doc.valid_from): frappe.throw(_("Committee Valid To cannot precede Valid From."))
    members=tuple(CommitteeMember(r.user,r.committee_role,bool(r.voting_member),r.alternate_for,r.member_weight,bool(r.recused),bool(r.active)) for r in doc.members)
    try: validate_mandate(CommitteeMandate(doc.name or "Current",doc.committee_type,doc.company,getdate(doc.valid_from),getdate(doc.valid_to),doc.quorum,members,disabled=bool(doc.disabled)))
    except Exception as exc: frappe.throw(str(exc))
    chairs=[r for r in doc.members if r.active and r.committee_role=="Chair"]
    if len(chairs)!=1: frappe.throw(_("Exactly one active committee Chair is required."))


def validate_evaluation_template(doc):
    weighted=[r.weight for r in doc.criteria if r.weight]
    if weighted: require_exact_hundred(weighted,f"{doc.evaluation_component} template weights")
    names=[(r.criterion or "").strip().lower() for r in doc.criteria]
    if len(names)!=len(set(names)): frappe.throw(_("Evaluation criteria cannot be duplicated."))


def validate_notice(doc):
    deadline = getattr(doc, "deadline", None)
    publish_on = getattr(doc, "publish_on", None)
    if deadline and publish_on and deadline <= publish_on:
        frappe.throw(_("Submission deadline must be after publication date."))
    if doc.published and not doc.route: doc.route=re.sub(r"[^a-z0-9]+","-",(doc.title or doc.name).lower()).strip("-")


def validate_bid_opening(doc):
    if not doc.committee: frappe.throw(_("Bid Opening Committee is required."))
    if not doc.minutes: frappe.throw(_("Bid Opening Minutes are required."))


def validate_evaluation_source(doc):
    if not doc.get("submission") or not doc.get("procurement_process"):
        return  # Native mandatory validation reports missing values.
    submission = frappe.get_doc("Procurement Submission", doc.submission)
    process = frappe.get_doc("Procurement Process", doc.procurement_process)
    from .permissions import _assigned
    field = {"Bid Precheck":"opening_committee","Technical Evaluation":"technical_committee","Financial Evaluation":"financial_committee"}.get(doc.doctype)
    if not frappe.has_permission("Procurement Submission", "read", doc=submission) and not (field and _assigned(process.name, field, frappe.session.user)):
        frappe.throw(_("Not permitted to evaluate this bid."), frappe.PermissionError)
    from .actions import PROCESS_STAGES
    if process.status not in PROCESS_STAGES[doc.doctype]["states"]:
        frappe.throw(_("The procurement process is not at the correct evaluation stage."))
    if submission.procurement_process != doc.procurement_process or submission.docstatus != 1:
        frappe.throw(_("Evaluation must reference a submitted bid from the same procurement process."))
    from .bid_versions import load_effective
    if submission.name not in {row["name"] for row in load_effective(process.name)}:
        frappe.throw(_("Only an effective submitted bid can be evaluated."))
    if doc.doctype in ("Technical Evaluation", "Financial Evaluation"):
        if not frappe.db.exists("Bid Precheck", {"procurement_process":process.name,
                                "submission":submission.name,"docstatus":1,"result":"Responsive"}):
            frappe.throw(_("A submitted responsive bid precheck is required."))
        if doc.doctype == "Financial Evaluation":
            method=frappe.get_doc("Procurement Method", process.procurement_method)
            if method.requires_technical_evaluation and not frappe.db.exists("Technical Evaluation",
                    {"procurement_process":process.name,"submission":submission.name,"docstatus":1,"result":"Passed"}):
                frappe.throw(_("A passed submitted technical evaluation is required before financial evaluation."))
    if doc.meta.has_field("supplier") and doc.get("supplier") != submission.supplier:
        frappe.throw(_("Evaluation Supplier must match the selected bid."))
    if doc.is_new():
        # The form can be opened in two sessions. Serialize inserts on the
        # process and check for a live evaluation of this type and submission.
        frappe.db.get_value("Procurement Process", doc.procurement_process, "name", for_update=True)
        duplicate = frappe.db.get_value(doc.doctype, {"procurement_process": doc.procurement_process,
                    "submission": doc.submission, "docstatus": ["<", 2]}, "name", for_update=True)
        if duplicate:
            frappe.throw(_("An active evaluation of this type already exists for this submission."))



def validate_preliminary(doc):
    validate_evaluation_source(doc)
    if doc.docstatus == 1 and doc.result not in ("Responsive", "Non-Responsive", "Disqualified"):
        frappe.throw(_("Resolve all preliminary clarifications before submission."))
    if doc.result in ("Non-Responsive","Disqualified") and not doc.reasons: frappe.throw(_("Reasons are required for exclusion or disqualification."))


def validate_award_recommendation(doc):
    summary=frappe.get_doc("Evaluation Summary",doc.evaluation_summary)
    if summary.procurement_process!=doc.procurement_process or (doc.docstatus==1 and summary.docstatus!=1):
        frappe.throw(_("Award recommendation must reference the submitted evaluation summary of the same procurement process."))
    if doc.docstatus == 1 and frappe.db.get_value("Procurement Process",doc.procurement_process,"status") != "Combined Evaluation Completed":
        frappe.throw(_("Complete the combined evaluation before submitting an award recommendation."))
    if doc.docstatus == 1 and doc.recommendation == "Recommend Award":
        if not summary.recommended_supplier or doc.recommended_supplier != summary.recommended_supplier or flt(doc.recommended_amount) <= 0:
            frappe.throw(_("Award recommendation requires the ranked supplier and a positive recommended amount."))


def validate_award_decision(doc):
    if doc.get("award_recommendation"):
        recommendation=frappe.get_doc("Award Recommendation",doc.award_recommendation)
        if recommendation.procurement_process!=doc.procurement_process or (doc.docstatus==1 and recommendation.docstatus!=1):
            frappe.throw(_("Award decision must reference the submitted recommendation of the same procurement process."))
    if doc.decision=="Approved":
        if not doc.awarded_supplier or flt(doc.awarded_amount) <= 0:
            frappe.throw(_("Awarded Supplier and positive Awarded Amount are required."))
        if not doc.get("award_recommendation") or recommendation.recommendation!="Recommend Award" or recommendation.recommended_supplier!=doc.awarded_supplier or flt(recommendation.recommended_amount)!=flt(doc.awarded_amount):
            frappe.throw(_("Approved award must match the supplier and amount of the award recommendation."))
        if doc.docstatus==1:
            if frappe.db.get_value("Procurement Process",doc.procurement_process,"status") != "Combined Evaluation Completed":
                frappe.throw(_("The process must complete combined evaluation before submitting the award."))
            frappe.db.get_value("Procurement Process",doc.procurement_process,"name",for_update=True)
            existing=frappe.db.get_value("Award Decision",{"procurement_process":doc.procurement_process,"decision":"Approved","docstatus":1,"name":["!=",doc.name or ""]},"name",for_update=True)
            if existing:frappe.throw(_("A submitted approved award already exists for this process."))


def validate_amendment(doc):
    if doc.extend_deadline and not doc.new_deadline: frappe.throw(_("New Deadline is required when extending the deadline."))
    if not doc.reason: frappe.throw(_("Amendment reason is required."))


def validate_clarification(doc):
    if doc.response and not doc.responded_on: doc.responded_on=frappe.utils.now_datetime()


def validate_complaint(doc):
    if not doc.received_on:
        doc.received_on = now_datetime()
    if doc.status in {"Under Review", "Additional Information Required", "Decision Issued", "Closed"} and not doc.assigned_to:
        frappe.throw(_("Assigned To is required after complaint receipt."))
    if doc.assigned_to and doc.assigned_to == doc.owner:
        frappe.throw(_("Complaint reviewer cannot be the complaint record owner."))
    if doc.status in {"Decision Issued", "Closed"} and not (doc.investigation_findings or "").strip():
        frappe.throw(_("Investigation Findings are required."))
    if doc.status in {"Decision Issued", "Closed"} and not (doc.decision or "").strip():
        frappe.throw(_("Decision is required."))
    if doc.status == "Closed":
        if not (doc.corrective_action or "").strip():
            frappe.throw(_("Corrective Action is required before closure."))
        if not doc.closed_on:
            doc.closed_on = now_datetime()
    elif doc.closed_on:
        doc.closed_on = None


def validate_framework(doc):
    if flt(doc.total_ceiling) <= 0:
        frappe.throw(_("Framework ceiling must be positive."))
    active = [r.supplier for r in doc.suppliers if r.active]
    if any(flt(r.ceiling_amount) < 0 or flt(r.ceiling_amount) > flt(doc.total_ceiling) for r in doc.suppliers):
        frappe.throw(_("Supplier ceiling must be between zero and the agreement ceiling."))
    if not active or len(active) != len(set(active)):
        frappe.throw(_("Configure at least one active supplier without duplicate active suppliers."))
    if getdate(doc.valid_to)<getdate(doc.valid_from): frappe.throw(_("Framework validity end cannot precede its start."))
    if flt(doc.consumed_amount)>flt(doc.total_ceiling): frappe.throw(_("Consumed amount cannot exceed the total ceiling."))
    if doc.selection_method=="Direct Allocation" and len([r for r in doc.suppliers if r.active])!=1: frappe.throw(_("Direct Allocation requires exactly one active supplier."))
