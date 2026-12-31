import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate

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


def material_request_header_project(doc):
    """Return the unambiguous header project; support native and QOrg fields."""
    headers = {doc.get("project"), doc.get("custom_project")} - {None, ""}
    return next(iter(headers)) if len(headers) == 1 else None


def material_request_row_project(doc, row):
    """Resolve a row's project with header fallback, not another row's project."""
    projects = {row.get("project"), row.get("custom_project")} - {None, ""}
    if projects:
        return next(iter(projects)) if len(projects) == 1 else None
    return material_request_header_project(doc)


def resolve_material_request_project(doc):
    """Return a project only when the entire request has an unambiguous scope.

    QOrg uses custom_project on the header and ERPNext project on item rows.
    A mixed or partially assigned request without a header must not inherit
    one item's project-specific policy.
    """
    headers = {doc.get("project"), doc.get("custom_project")} - {None, ""}
    if len(headers) > 1:
        return None
    header = next(iter(headers), None)
    projects = set(headers)
    for row in doc.get("items") or []:
        row_projects = {row.get("project"), row.get("custom_project")} - {None, ""}
        projects.update(row_projects or {header})
    return next(iter(projects)) if len(projects) == 1 else None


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
    if not rules:
        frappe.throw(
            _(
                "No active Procurement Policy Rule is configured. Configure and submit a rule "
                "for Company {0}, Currency {1}, Procurement Type {2}, and the applicable amount range."
            ).format(doc.company, context.currency, procurement_type)
        )

    try:
        result = resolve_policy(context, rules)
    except PolicyResolutionError:
        fallback = get_company_effective_setting("default_procurement_policy", doc.company)
        if not fallback:
            raise
        fallback_rule = next((rule for rule in rules if rule.name == fallback), None)
        if not fallback_rule or not fallback_rule.matches(context):
            raise
        result = {
            "rule": fallback_rule.name,
            "method": fallback_rule.procurement_method,
            "requirements": dict(fallback_rule.requirements),
            "reason": "Matched the configured fallback procurement policy after no higher-precedence rule matched.",
        }
    method = frappe.get_doc("Procurement Method", result["method"])
    # A previously valid rule can outlive cancellation or disabling of its
    # method. Fail closed instead of silently using a now-ineligible route.
    require_active_procurement_method(method, result["method"])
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
