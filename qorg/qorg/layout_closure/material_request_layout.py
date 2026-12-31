"""Reconcile only the presentation of the native Material Request and item.

Frappe v16 gives the DocType field_order Property Setter precedence over
Custom Field.insert_after. Use the complete merged metadata order so standard
and local custom fields are preserved on both fresh and upgraded sites.
"""
from __future__ import annotations

import json

import frappe

REQUEST = "Material Request"
ITEM = "Material Request Item"

# The purchase-only sections use 2, 2, 3 and 1 columns, respectively.
PROCUREMENT_FIELDS = (
    "qorg_procurement_section",
    "custom_procurement_type",
    "custom_procurement_policy_rule",
    "custom_procurement_method",
    "custom_procurement_next_action",
    "qorg_procurement_policy_column_2",
    "custom_procurement_risk_level",
    "custom_estimated_procurement_value",
    "custom_minimum_quotations",
    "custom_requires_procurement_process",
    "custom_procurement_process",
    "route_planning_section",
    "qorg_route_approval_status",
    "qorg_route_reason",
    "route_planning_column",
    "qorg_route_approval_reference",
    "qorg_route_approved_by",
    "qorg_route_approved_on",
    "qorg_procurement_requirements_section",
    "custom_requires_public_notice",
    "custom_requires_opening_committee",
    "custom_requires_technical_evaluation",
    "qorg_procurement_requirements_column_2",
    "custom_requires_financial_evaluation",
    "custom_requires_two_envelope",
    "custom_requires_contract",
    "qorg_procurement_requirements_column_3",
    "custom_technical_weight",
    "custom_financial_weight",
    "custom_technical_threshold",
    "qorg_procurement_exception_section",
    "custom_procurement_exception_reason",
    "custom_procurement_policy_snapshot",
)

ISSUE_FIELDS = (
    "custom_issue_usage_type", "custom_issue_purpose", "custom_workplan_activity",
    "custom_delivery_location", "custom_required_delivery_date",
    "issue_context_column", "custom_recipient_type", "custom_recipient_employee",
    "custom_return_expected", "custom_expected_return_date", "custom_issue_status",
)

ITEM_ESTIMATE_FIELDS = (
    "qorg_estimate_section",
    "custom_estimated_unit_cost", "custom_estimated_amount",
    "custom_estimated_base_amount", "custom_estimate_base_currency",
    "qorg_estimate_column_2",
    "custom_estimate_currency", "custom_estimate_exchange_rate", "custom_estimate_source",
    "qorg_estimate_column_3",
    "custom_estimate_reference", "custom_non_stock_procurement_type",
    "qorg_specification_section", "custom_required_specification",
    "qorg_delivery_section", "custom_required_delivery_location",
    "qorg_delivery_column_2", "custom_required_delivery_date",
)

# Only superseded layout controls, never business/data fields. The second
# requester column had only a typically hidden designation; combine it with
# the requester and retain the date column.
OBSOLETE_REQUEST_COLUMNS = {
    "qorg_procurement_column_2": "qorg_procurement_policy_column_2",
    "qorg_procurement_column_3": "custom_requires_public_notice",
    "custom_column_break_j7xuw": "custom_requested_by1",
}


def _move_after(order, anchor, fields):
    """Move known fields as a contiguous group, retaining every other field."""
    if anchor not in order:
        return order
    selected = [name for name in fields if name in order and name != anchor]
    selected_set = set(selected)
    result = [name for name in order if name not in selected_set]
    index = result.index(anchor) + 1
    return result[:index] + selected + result[index:]


def planned_order(doctype, order):
    """Pure, idempotent ordering. Unknown names retain their relative order."""
    order = list(order)
    if doctype == REQUEST:
        order = _move_after(order, "column_break5", ("set_from_warehouse", "set_warehouse"))
        order = _move_after(order, "amended_from", PROCUREMENT_FIELDS)
        order = _move_after(order, "issue_context_section", ISSUE_FIELDS)
        order = _move_after(order, "custom_requested_by", (
            "custom_requested_by1", "custom_designation",
            "custom_column_break_gk96f", "custom_date",
        ))
    elif doctype == ITEM:
        order = _move_after(order, "quantity_and_warehouse", (
            "qty", "uom", "conversion_factor", "col_break2",
            "warehouse", "from_warehouse", "stock_uom", "stock_qty",
        ))
        # Keep the native rate, price list rate and amount before the estimate.
        # Inserting the estimate after rate used to strand amount and its
        # native column break inside Required Delivery.
        order = _move_after(order, "rate_and_amount_section_break", (
            "rate", "price_list_rate", "col_break3", "amount",
            *ITEM_ESTIMATE_FIELDS,
        ))
    return order


def _remove_obsolete_columns():
    removed = []
    for fieldname, replacement in OBSOLETE_REQUEST_COLUMNS.items():
        name = f"{REQUEST}-{fieldname}"
        if frappe.db.get_value("Custom Field", name, "fieldtype") != "Column Break":
            continue
        if not frappe.get_meta(REQUEST, cached=False).has_field(replacement):
            continue
        # Preserve any existing custom field which used this layout-only anchor.
        for dependent in frappe.get_all("Custom Field", filters={
            "dt": REQUEST, "insert_after": fieldname,
        }, pluck="name"):
            frappe.db.set_value("Custom Field", dependent, "insert_after", replacement,
                                update_modified=False)
        frappe.delete_doc("Custom Field", name, ignore_permissions=True, force=True)
        frappe.clear_cache(doctype=REQUEST)
        removed.append(fieldname)
    return removed


def _set_field_order(doctype, order):
    name = f"{doctype}-main-field_order"
    existing = frappe.db.get_value("Property Setter", name, "value")
    if existing:
        try:
            if json.loads(existing) == order:
                return False
        except (TypeError, ValueError):
            pass
    value = json.dumps(order, ensure_ascii=False)
    if frappe.db.exists("Property Setter", name):
        frappe.db.set_value("Property Setter", name, "value", value, update_modified=False)
    else:
        # The same setter that Customize Form uses in Frappe v16.
        frappe.make_property_setter({
            "doctype": doctype, "doctype_or_field": "DocType",
            "property": "field_order", "property_type": "Data", "value": value,
        }, module="QOrg")
    frappe.clear_cache(doctype=doctype)
    return True


def reconcile_material_request_layout():
    """Run after all QOrg metadata writers; no transaction records are edited."""
    changed = []
    removed = []
    if frappe.db.exists("DocType", REQUEST):
        # Existing route approval fields carry purchase-specific semantics;
        # preserve those when moving the legacy route section into Details.
        name = f"{REQUEST}-route_planning_section"
        condition = 'eval:doc.material_request_type == "Purchase"'
        if (frappe.db.exists("Custom Field", name)
                and frappe.db.get_value("Custom Field", name, "depends_on") != condition):
            frappe.db.set_value("Custom Field", name, "depends_on", condition,
                                update_modified=False)
            frappe.clear_cache(doctype=REQUEST)
        removed = _remove_obsolete_columns()
    for doctype in (REQUEST, ITEM):
        if not frappe.db.exists("DocType", doctype):
            continue
        current = [field.fieldname for field in frappe.get_meta(doctype, cached=False).fields]
        desired = planned_order(doctype, current)
        if len(desired) != len(current) or set(desired) != set(current):
            raise ValueError(f"Layout reconciliation would lose fields in {doctype}")
        if _set_field_order(doctype, desired):
            changed.append(doctype)
    return {"changed": changed, "removed_layout_columns": removed}
