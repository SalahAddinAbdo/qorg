import frappe
from frappe import _


PROCESS_STAGES = {
    "Procurement Notice": {
        "field": "procurement_process",
        "states": ["Setup Approved", "Published or Invited"],
    },
    "Procurement Bid Opening": {
        "field": "procurement_process",
        "states": ["Submission Closed", "Opening Completed"],
    },
    "Bid Precheck": {
        "field": "procurement_process",
        "states": ["Opening Completed"],
    },
    "Technical Evaluation": {
        "field": "procurement_process",
        "states": ["Opening Completed", "Technical Evaluation Approved"],
    },
    "Financial Evaluation": {
        "field": "procurement_process",
        "states": ["Technical Evaluation Approved", "Financial Evaluation Approved"],
    },
    "Evaluation Summary": {
        "field": "procurement_process",
        "states": ["Financial Evaluation Approved", "Combined Evaluation Completed"],
    },
    "Award Recommendation": {
        "field": "procurement_process",
        "states": ["Combined Evaluation Completed"],
    },
    "Award Decision": {
        "field": "procurement_process",
        "states": ["Combined Evaluation Completed", "Award Approved"],
    },
    "Contract": {
        "field": "procurement_process",
        "states": ["Award Approved", "Closed"],
    },
}


def _readable_name(doctype, name):
    if name:
        frappe.get_doc(doctype, name).check_permission("read")
    return name


def _submitted_mr(name):
    doc = frappe.get_doc("Material Request", name)
    doc.check_permission("read")

    if doc.docstatus != 1 or doc.material_request_type != "Purchase" or doc.get("status") == "Stopped":
        frappe.throw(_("A submitted, non-stopped Purchase Material Request is required."))

    return doc


def _has_submitted_rfq(material_request):
    return bool(
        frappe.db.exists(
            "Request for Quotation Item",
            {
                "material_request": material_request,
                "parenttype": "Request for Quotation",
                "docstatus": 1,
            },
        )
    )


def validate_standard_buying_action(material_request, requested_action, purchase_order=None):
    """Enforce the procurement route selected by the applied policy.

    A policy routed to the managed Procurement Process cannot bypass that cycle
    through a standard RFQ or a direct Purchase Order. A standard RFQ route may
    proceed to Purchase Order only after a submitted RFQ exists for the Material
    Request. Direct Purchase Order routes remain available without an RFQ.
    """
    doc = _submitted_mr(material_request)
    expected_action = doc.get("custom_procurement_next_action")

    supported_actions = {
        "Create Procurement Process",
        "Create RFQ",
        "Create Purchase Order",
    }
    if requested_action not in {"Create RFQ", "Create Purchase Order"}:
        frappe.throw(_("Unsupported standard buying action: {0}").format(requested_action))

    if expected_action not in supported_actions:
        frappe.throw(
            _(
                "Material Request {0} does not have a valid procurement action. "
                "Revalidate the Material Request before continuing."
            ).format(doc.name)
        )

    if expected_action == "Create Procurement Process":
        if requested_action != "Create Purchase Order" or purchase_order is None:
            frappe.throw(_("Continue this Material Request through its Procurement Process."))
        processes = frappe.get_all("Procurement Process", filters={"material_request":doc.name,
                                  "docstatus":["<",2]}, fields=["name","status","company","currency"],
                                  limit_page_length=2)
        if len(processes) != 1 or processes[0].status not in ("Award Approved","Closed"):
            frappe.throw(_("The Procurement Process must have an approved award before ordering."))
        process = processes[0]
        from .stage_controls import approved_award
        award = approved_award(process.name)
        if purchase_order.supplier != award.awarded_supplier or purchase_order.company != process.company or purchase_order.currency != process.currency:
            frappe.throw(_("Purchase Order supplier, company and currency must match the approved award and process."))
        return

    if requested_action == "Create RFQ" and expected_action != "Create RFQ":
        frappe.throw(
            _(
                "The applied procurement policy for Material Request {0} requires "
                "{1}, not a Request for Quotation."
            ).format(doc.name, expected_action)
        )

    if requested_action == "Create Purchase Order":
        if expected_action == "Create Purchase Order":
            return

        if expected_action == "Create RFQ" and _has_submitted_rfq(doc.name):
            return

        frappe.throw(
            _(
                "A submitted Request for Quotation is required before creating a "
                "Purchase Order for Material Request {0}."
            ).format(doc.name)
        )


@frappe.whitelist()
def get_procurement_action_state(material_request):
    doc = _submitted_mr(material_request)
    existing = frappe.db.get_value(
        "Procurement Process",
        {"material_request": doc.name, "docstatus": ["<", 2]},
        "name",
    )
    return {
        "expected_action": doc.custom_procurement_next_action,
        "existing_procurement_process": _readable_name("Procurement Process", existing),
        "policy_rule": doc.custom_procurement_policy_rule,
        "procurement_method": doc.custom_procurement_method,
        "estimated_value": doc.custom_estimated_procurement_value,
    }


@frappe.whitelist(methods=["POST"])
def create_or_open_procurement_process(material_request):
    doc = _submitted_mr(material_request)
    frappe.db.get_value("Material Request", doc.name, "name", for_update=True)
    doc = _submitted_mr(material_request)
    if doc.custom_procurement_next_action != "Create Procurement Process":
        frappe.throw(_("The applied procurement policy does not permit a Procurement Process."))

    existing = frappe.db.get_value(
        "Procurement Process",
        {"material_request": doc.name, "docstatus": ["<", 2]},
        "name", for_update=True,
    )
    if existing:
        return _readable_name("Procurement Process", existing)

    if not frappe.has_permission("Procurement Process", "create"):
        frappe.throw(_("Not permitted to create Procurement Process."), frappe.PermissionError)

    from .doctype_validators import require_active_procurement_method
    from .material_request import resolve_material_request_project

    method = frappe.get_doc("Procurement Method", doc.custom_procurement_method)
    require_active_procurement_method(method, doc.custom_procurement_method)
    if not method.requires_procurement_process:
        frappe.throw(_("The selected procurement method does not require a Procurement Process."))
    process = frappe.get_doc(
        {
            "doctype": "Procurement Process",
            "status": "Draft Setup",
            "technical_weight": method.default_technical_weight or 0,
            "financial_weight": method.default_financial_weight or 0,
            "technical_threshold": method.default_technical_threshold or 0,
            "two_envelope": method.requires_two_envelope or 0,
            "material_request": doc.name,
            "company": doc.company,
            "project": resolve_material_request_project(doc),
            "currency": frappe.get_cached_value("Company", doc.company, "default_currency"),
            "estimated_value": doc.custom_estimated_procurement_value,
            "procurement_type": doc.custom_procurement_type,
            "policy_rule": doc.custom_procurement_policy_rule,
            "procurement_method": doc.custom_procurement_method,
            "title": doc.title or doc.name,
        }
    )
    process.insert()
    return process.name


@frappe.whitelist(methods=["POST"])
def create_or_open_process_stage(process_name, target_doctype, defaults=None):
    if target_doctype not in PROCESS_STAGES:
        frappe.throw(_("Unsupported procurement stage."))

    process = frappe.get_doc("Procurement Process", process_name)
    process.check_permission("read")
    spec = PROCESS_STAGES[target_doctype]

    if process.docstatus == 2 or process.status not in spec["states"]:
        frappe.throw(
            _("{0} cannot be created while the process is in {1}.").format(
                target_doctype, process.status
            )
        )

    defaults = frappe.parse_json(defaults) if isinstance(defaults, str) else (defaults or {})
    if not isinstance(defaults, dict):
        frappe.throw(_("Invalid procurement stage defaults."))
    if target_doctype == "Contract":
        if defaults:
            frappe.throw(_("Contract defaults must come from the approved award."))
        awards = frappe.get_all("Award Decision", filters={"procurement_process": process.name,
                                "docstatus": 1, "decision": "Approved"}, pluck="name", limit_page_length=2)
        if len(awards) != 1:
            frappe.throw(_("Open the intended submitted Award Decision to create its Contract."))
        return create_or_open_contract(awards[0])

    values = {spec["field"]: process.name}
    unique = {spec["field"]: process.name, "docstatus": ["<", 2]}
    if target_doctype in {"Bid Precheck", "Technical Evaluation", "Financial Evaluation"}:
        if set(defaults) - {"submission", "supplier"} or not defaults.get("submission"):
            frappe.throw(_("Open an eligible Procurement Submission to create this evaluation."))
        submission = frappe.get_doc("Procurement Submission", defaults["submission"])
        from .permissions import _assigned
        field={"Bid Precheck":"opening_committee","Technical Evaluation":"technical_committee","Financial Evaluation":"financial_committee"}[target_doctype]
        if not _assigned(process.name,field,frappe.session.user):
            submission.check_permission("read")
        if submission.procurement_process != process.name or submission.docstatus != 1 or submission.submission_status in ("Withdrawn", "Disqualified", "Superseded"):
            frappe.throw(_("The submission must be eligible and belong to this procurement process."))
        if defaults.get("supplier") and defaults["supplier"] != submission.supplier:
            frappe.throw(_("Supplier must match the selected submission."))
        values["submission"] = unique["submission"] = submission.name
        if frappe.get_meta(target_doctype).has_field("supplier"):
            values["supplier"] = submission.supplier
    elif defaults:
        frappe.throw(_("This stage does not accept caller-supplied defaults."))

    existing = frappe.db.get_value(target_doctype, unique, "name")
    if existing:
        return {"existing": _readable_name(target_doctype, existing)}
    if not frappe.has_permission(target_doctype, "create"):
        frappe.throw(_("Not permitted to create {0}.").format(target_doctype), frappe.PermissionError)
    committee_field = {"Procurement Bid Opening":"opening_committee", "Bid Precheck":"opening_committee",
                       "Technical Evaluation":"technical_committee", "Financial Evaluation":"financial_committee"}.get(target_doctype)
    if committee_field and process.get(committee_field):
        values["committee"] = process.get(committee_field)
    if target_doctype == "Financial Evaluation" and process.get("currency"):
        values["currency"] = process.currency
    if target_doctype == "Technical Evaluation" and process.get("technical_threshold") is not None:
        values["technical_threshold"] = process.technical_threshold
    # Mandatory fields (committee, scores, rationale, deadline...) are filled
    # in the native form prior to saving, not inserted as an invalid document.
    return {"defaults": values}


def _unified_contract_type(process):
    # procurement_method is a Link ID (e.g. PRO-2026-00001), not a
    # description of the goods/services/works to be contracted.
    return {
        "Goods": "Goods Supply Contract",
        "Services": "Service Contract",
        "Works": "Works Contract",
        "Consultancy": "Consultancy Contract",
    }.get(process.get("procurement_type"))  # Mixed: require the user to select the type.


@frappe.whitelist(methods=["POST"])
def create_or_open_contract(award_decision):
    award = frappe.get_doc("Award Decision", award_decision)
    award.check_permission("read")
    if award.docstatus != 1 or award.decision != "Approved":
        frappe.throw(_("The award decision must be Approved before contract creation."))
    existing = frappe.db.get_value("Contract", {"qorg_award_decision": award.name, "docstatus": ["<", 2]}, "name")
    if existing:
        return {"existing": _readable_name("Contract", existing)}
    process = frappe.get_doc("Procurement Process", award.procurement_process)
    process.check_permission("read")
    if not frappe.has_permission("Contract", "create"):
        frappe.throw(_("Not permitted to create Contract."), frappe.PermissionError)
    if process.docstatus == 2 or process.status not in ("Award Approved", "Closed"):
        frappe.throw(_("The procurement award must be approved."))
    return {"defaults": {
        "party_type": "Supplier", "party_name": award.awarded_supplier,
        "qorg_award_decision": award.name, "qorg_procurement_process": process.name,
        "qorg_contract_type": _unified_contract_type(process),
        "qorg_contract_value": award.awarded_amount, "qorg_company": process.company,
        "qorg_project": process.project, "qorg_currency": process.currency,
        "qorg_contract_title": process.title, "qorg_lifecycle_status": "Under Review"
    }}


@frappe.whitelist(methods=["POST"])
def create_or_open_contract_record(contract_name, target_doctype):
    allowed = {
        "Commitment Ledger": "procurement_process",
        "Procure Acceptance": "procurement_process",
        "Contract Amendment": "contract",
    }
    if target_doctype not in allowed:
        frappe.throw(_("Unsupported contract action."))

    contract = frappe.get_doc("Contract", contract_name)
    contract.check_permission("read")

    if contract.qorg_lifecycle_status not in ("Active", "Under Review", "Pending Approval"):
        frappe.throw(_("The contract must be active or under approval."))
    process_name = contract.get("qorg_procurement_process")
    if target_doctype != "Contract Amendment":
        if not process_name:
            frappe.throw(_("This contract has no linked Procurement Process."))
        frappe.get_doc("Procurement Process", process_name).check_permission("read")

    if target_doctype == "Commitment Ledger":
        filters = {"procurement_process": process_name, "docstatus": ["<", 2],
                   "company": contract.qorg_company}
        for field in ("project", "budget_line"):
            value = contract.get("qorg_" + field)
            if value:
                filters[field] = value
        # Multiple budget line ledgers are valid. Let the user choose in the
        # native filtered list rather than selecting an arbitrary record.
        return {"filters": filters}

    if not frappe.has_permission(target_doctype, "create"):
        frappe.throw(_("Not permitted to create {0}.").format(target_doctype), frappe.PermissionError)
    meta = frappe.get_meta(target_doctype)
    values = {}
    for field, value in (("procurement_process", process_name), ("contract", contract.name),
                         ("company", contract.qorg_company), ("project", contract.qorg_project),
                         ("budget_line", contract.qorg_budget_line), ("currency", contract.qorg_currency)):
        if value and meta.has_field(field):
            values[field] = value
    return {"defaults": values}
