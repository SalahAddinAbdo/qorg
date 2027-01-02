import frappe
from frappe import _
from frappe.utils import getdate, nowdate

from .request_scope import (material_request_header_project, material_request_row_project,
                            resolve_material_request_project)
from .estimate_currency import company_currency, request_estimate, apply_estimate, total_base_amount
from .classification import resolve_procurement_type
from .doctype_validators import require_active_procurement_method
from .policy_engine import PolicyContext, PolicyRule, PolicyResolutionError, resolve_policy
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
from qorg.qorg.procurement_contracting.settings import get_setting
from qorg.qorg.enterprise_foundation.effective_settings import is_company_setting_enabled


def is_extended_procurement_enabled(doc):
    """Resolve company override -> legacy feature row -> Buying Settings."""
    global_enabled = bool(get_setting("enable_extended_procurement"))
    return is_company_setting_enabled(
        "enable_procurement_controls",
        doc.company,
        global_doctype="Buying Settings",
        global_fieldname="qorg_enable_extended_procurement",
        default=global_enabled,
    )


def apply_procurement_policy(doc):
    """Resolve and apply the effective procurement policy to a Purchase MR."""
    if doc.material_request_type != "Purchase":
        return False

    currency = company_currency(doc)
    rates = {}
    estimates = []
    for row in doc.get("items") or []:
        estimate = request_estimate(doc, row, currency=currency, rates=rates)
        apply_estimate(row, estimate)
        estimates.append(estimate)

    total = total_base_amount(estimates)
    doc.custom_estimated_procurement_value = total
    if not is_extended_procurement_enabled(doc):
        return False

    procurement_type = doc.get("custom_procurement_type") or resolve_procurement_type(doc.get("items") or [])
    doc.custom_procurement_type = procurement_type
    context = PolicyContext(
        doc.company,
        currency,
        procurement_type,
        total,
        getdate(doc.transaction_date or nowdate()),
        risk_level=doc.get("custom_procurement_risk_level") or None,
        project=resolve_material_request_project(doc),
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
    try:
        result = resolve_policy(context, rules)
    except PolicyResolutionError as error:
        fallback = get_company_effective_setting("default_procurement_policy", doc.company)
        fallback_rule = next((rule for rule in rules if rule.name == fallback), None)
        if fallback_rule and fallback_rule.matches(context):
            result = {
                "rule": fallback_rule.name,
                "method": fallback_rule.procurement_method,
                "requirements": dict(fallback_rule.requirements),
                "reason": "Matched the configured fallback procurement policy after no higher-precedence rule matched.",
            }
        else:
            # An unmatched or ambiguous configuration is a validation issue,
            # not an unhandled server exception. Keep the procurement gate
            # closed and give the administrator the exact matching context.
            from frappe.utils import escape_html
            details = _("Company: {0}; Currency: {1}; Procurement Type: {2}; Estimated Value: {3}; Transaction Date: {4}; Project: {5}; Risk Level: {6}.").format(
                *(escape_html(str(value or "—")) for value in (
                    context.company, context.currency, context.procurement_type,
                    context.estimated_value if context.estimated_value else "0",
                    context.transaction_date, context.project, context.risk_level,
                ))
            )
            if any(rule.matches(context) for rule in rules):
                message = _("More than one active Procurement Policy Rule has the same precedence. Review the competing rules: {0}").format(escape_html(str(error)))
            else:
                message = _("No active Procurement Policy Rule matches this request. Configure and submit a rule covering its company, company currency, procurement type, amount range and transaction date. Review any project or risk restrictions.")
            frappe.throw(message + "<br>" + details, title=_("Procurement Policy Configuration"))
    method = frappe.get_doc("Procurement Method", result["method"])
    # A previously valid rule can outlive cancellation or disabling of its
    # method. Fail closed instead of silently using a now-ineligible route.
    require_active_procurement_method(method, result["method"])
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
