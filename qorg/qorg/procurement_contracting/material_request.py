import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

from .classification import resolve_procurement_type
from .policy_engine import PolicyContext, PolicyRule, resolve_policy
from qorg.qorg.procurement_contracting.settings import get_setting


def is_extended_procurement_enabled(doc):
    """Return the effective extended-procurement feature state for this company."""
    if not get_setting("enable_extended_procurement"):
        return False
    if frappe.db.exists("DocType", "Company Feature Settings"):
        enabled = frappe.db.get_value(
            "Company Feature Settings",
            {"company": doc.company},
            "extended_procurement",
        )
        if enabled is not None and not int(enabled or 0):
            return False
    return True


def apply_procurement_policy(doc):
    """Resolve and apply the effective procurement policy to a Purchase MR."""
    if doc.material_request_type != "Purchase" or not is_extended_procurement_enabled(doc):
        return False

    total = 0
    for row in doc.items:
        row.custom_estimated_amount = flt(row.qty) * flt(
            getattr(row, "custom_estimated_unit_cost", 0)
        )
        total += flt(row.custom_estimated_amount)

    procurement_type = doc.get("custom_procurement_type") or resolve_procurement_type(doc.items)
    doc.custom_procurement_type = procurement_type
    context = PolicyContext(
        doc.company,
        frappe.get_cached_value("Company", doc.company, "default_currency"),
        procurement_type,
        total,
        getdate(doc.transaction_date or nowdate()),
        project=doc.get("project"),
    )
    rules = [
        PolicyRule(
            row.name,
            row.company,
            row.currency,
            row.procurement_type,
            row.minimum_amount,
            row.maximum_amount,
            row.procurement_method,
            row.priority,
            row.effective_from,
            row.effective_to,
            row.risk_level,
            row.project,
            None,
            None,
            row.emergency_only,
            False,
            {},
        )
        for row in frappe.get_all(
            "Procurement Policy Rule",
            filters={"docstatus": 1, "disabled": 0},
            fields=["*"],
        )
    ]
    if not rules:
        frappe.throw(
            _(
                "No active Procurement Policy Rule is configured. Configure and submit a rule "
                "for Company {0}, Currency {1}, Procurement Type {2}, and the applicable amount range."
            ).format(doc.company, context.currency, procurement_type)
        )

    result = resolve_policy(context, rules)
    method = frappe.get_doc("Procurement Method", result["method"])
    doc.custom_estimated_procurement_value = total
    doc.custom_procurement_policy_rule = result["rule"]
    doc.custom_procurement_method = result["method"]
    doc.custom_requires_procurement_process = method.requires_procurement_process
    doc.custom_procurement_next_action = (
        "Create Procurement Process"
        if method.requires_procurement_process
        else ("Create RFQ" if method.uses_standard_rfq else "Create Purchase Order")
    )
    doc.custom_minimum_quotations = method.default_minimum_quotations or 0
    doc.custom_requires_public_notice = method.requires_public_notice
    doc.custom_requires_opening_committee = method.requires_opening_committee
    doc.custom_requires_technical_evaluation = method.requires_technical_evaluation
    doc.custom_requires_financial_evaluation = method.requires_financial_evaluation
    doc.custom_requires_two_envelope = method.requires_two_envelope
    doc.custom_technical_weight = method.default_technical_weight or get_setting(
        "default_technical_weight", 70
    )
    doc.custom_financial_weight = method.default_financial_weight or get_setting(
        "default_financial_weight", 30
    )
    doc.custom_technical_threshold = method.default_technical_threshold or get_setting(
        "default_technical_threshold", 70
    )
    doc.custom_requires_contract = method.requires_procurement_process
    return True


class MaterialRequestProcurementMixin:
    def validate(self):
        super().validate()
        apply_procurement_policy(self)
