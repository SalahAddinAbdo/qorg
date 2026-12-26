import hashlib, json
import frappe
from frappe import _
from .decimal_utils import require_exact_hundred

EVALUATION_DOCTYPES = {
    "Preliminary": "Bid Precheck",
    "Technical": "Technical Evaluation",
    "Financial": "Financial Evaluation",
}

def snapshot_payload(doc):
    criteria = [r.as_dict(no_nulls=True) for r in doc.get("criteria") or []]
    payload = {
        "policy_rule": doc.policy_rule,
        "procurement_method": doc.procurement_method,
        "procurement_type": doc.procurement_type,
        "technical_weight": doc.technical_weight or 0,
        "financial_weight": doc.financial_weight or 0,
        "technical_threshold": doc.technical_threshold or 0,
        "two_envelope": int(doc.two_envelope or 0),
        "criteria": criteria,
    }
    return payload

def validate_process_setup(doc):
    components=[]
    if doc.technical_weight: components.append(doc.technical_weight)
    if doc.financial_weight: components.append(doc.financial_weight)
    if components: require_exact_hundred(components, "evaluation component weights")
    grouped={}
    for row in doc.get("criteria") or []:
        if row.get("weight") and row.get("component") not in ("Preliminary", None, ""):
            grouped.setdefault(row.component, []).append(row.weight)
    for component, weights in grouped.items():
        require_exact_hundred(weights, f"{component} criterion weights")

def validate_approval_setup(doc, method):
    from .decimal_utils import decimal
    tw = decimal(doc.technical_weight or 0)
    fw = decimal(doc.financial_weight or 0)
    if (not method.requires_technical_evaluation and tw) or (not method.requires_financial_evaluation and fw):
        frappe.throw(_("Evaluation weights must match the procurement method."))
    if method.requires_technical_evaluation or method.requires_financial_evaluation:
        require_exact_hundred([tw, fw], "evaluation component weights")
    if not 0 <= decimal(doc.technical_threshold or 0) <= 100:
        frappe.throw(_("Technical threshold must be between 0 and 100."))
    if method.requires_technical_evaluation and not any(row.component == "Technical" for row in doc.criteria or []):
        frappe.throw(_("Configure technical criteria before setup approval."))
    if method.requires_two_envelope and not doc.two_envelope:
        frappe.throw(_("The selected method requires the two-envelope process."))
    for required, field, kind in (
        (method.requires_main_committee, "main_committee", "Main"),
        (method.requires_opening_committee, "opening_committee", "Bid Opening"),
        (method.requires_technical_evaluation, "technical_committee", "Technical Evaluation"),
        (method.requires_financial_evaluation, "financial_committee", "Financial Evaluation"),
    ):
        if not required:
            continue
        if not doc.get(field):
            frappe.throw(_("Assign the {0} committee before approval.").format(kind))
        committee = frappe.get_doc("Procure Committee", doc.get(field))
        if committee.docstatus != 1 or committee.disabled or committee.company != doc.company or committee.committee_type != kind:
            frappe.throw(_("The {0} committee is not a valid submitted committee of this company.").format(kind))
        from frappe.utils import getdate, nowdate
        if not getdate(committee.valid_from) <= getdate(nowdate()) <= getdate(committee.valid_to):
            frappe.throw(_("The {0} committee mandate is not currently valid.").format(kind))


def freeze_setup(doc):
    validate_process_setup(doc)
    payload=snapshot_payload(doc)
    raw=json.dumps(payload, sort_keys=True, default=str, separators=(",", ":"))
    doc.setup_frozen=1
    doc.frozen_hash=hashlib.sha256(raw.encode()).hexdigest()
    doc.policy_snapshot=raw
    return doc.frozen_hash

def _criterion_values(doc):
    technical_fields = {"name", "owner", "creation", "modified", "modified_by", "docstatus",
                        "parent", "parentfield", "parenttype", "idx", "doctype"}
    return [{key: value for key, value in row.as_dict(no_nulls=True).items()
             if key not in technical_fields} for row in doc.get("criteria") or []]


def assert_not_frozen(doc):
    if doc.is_new():
        doc.setup_frozen = 0
        doc.frozen_hash = None
        doc.policy_snapshot = None
        return
    old = doc.get_doc_before_save() or frappe.get_doc(doc.doctype, doc.name)
    if not old.setup_frozen:
        # Caller-supplied snapshots are never accepted, even before approval.
        doc.setup_frozen = 0
        doc.frozen_hash = old.frozen_hash
        doc.policy_snapshot = old.policy_snapshot
        return
    protected = ("policy_rule", "procurement_method", "procurement_type", "technical_weight",
                 "financial_weight", "technical_threshold", "two_envelope", "setup_frozen",
                 "company", "project", "currency", "material_request", "estimated_value",
                 "main_committee", "opening_committee", "technical_committee", "financial_committee",
                 "frozen_hash", "policy_snapshot")
    changed = [f for f in protected if doc.get(f) != old.get(f)]
    if changed or _criterion_values(doc) != _criterion_values(old):
        frappe.throw(_("Frozen procurement setup cannot be changed. Create a Procurement Amendment."))


def freeze_approved_setup(doc):
    old = doc.get_doc_before_save()
    if old and old.status == "Draft Setup" and doc.status == "Setup Approved":
        freeze_setup(doc)



def copy_template(process, template_name, component):
    if not template_name: return
    template=frappe.get_doc("Eval Template",template_name)
    process.set("criteria", [r for r in process.get("criteria") if r.component != component])
    for row in template.criteria:
        process.append("criteria", {"component":component,"criterion":row.criterion,"scoring_method":row.scoring_method,"maximum_score":row.maximum_score,"weight":row.weight,"mandatory":row.mandatory,"minimum_passing_score":row.minimum_passing_score,"description":row.description})

def generate_evaluation_documents(process_name):
    process=frappe.get_doc("Procurement Process",process_name)
    submissions=frappe.get_all("Procurement Submission",filters={"procurement_process":process.name,"docstatus":1},fields=["name","supplier"])
    method=frappe.get_doc("Procurement Method",process.procurement_method)
    created=[]
    for item in submissions:
        if not frappe.db.exists("Bid Precheck",{"procurement_process":process.name,"submission":item.name}):
            d=frappe.get_doc({"doctype":"Bid Precheck","procurement_process":process.name,"submission":item.name,"result":"Pending"}).insert(ignore_permissions=True); created.append(d.name)
        if method.requires_technical_evaluation and not frappe.db.exists("Technical Evaluation",{"procurement_process":process.name,"submission":item.name}):
            d=frappe.get_doc({"doctype":"Technical Evaluation","procurement_process":process.name,"submission":item.name,"supplier":item.supplier,"evaluation_mode":"Individual","technical_threshold":process.technical_threshold,"result":"Pending"}).insert(ignore_permissions=True); created.append(d.name)
    return created
