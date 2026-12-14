"""Validated optional filters for registered Executive Brief indicators.

All filters are additive to the mandatory definition and company filters.
"""
from __future__ import annotations
import frappe
from datetime import date, datetime
from math import isfinite
from frappe.utils import nowdate

OPERATORS = {"=", "!=", ">", ">=", "<", "<="}
VALUE_SOURCES = {"Fixed Value", "Current User", "Current Company", "Today"}
FIELD_TYPES = {"Data", "Link", "Select", "Int", "Float", "Currency", "Percent", "Date", "Datetime", "Check"}


def available_filter_fields(doctype):
    meta = frappe.get_meta(doctype)
    return {f.fieldname: f for f in meta.fields if f.fieldname and f.fieldtype in FIELD_TYPES and not f.hidden}


def resolve_metric_filter(key, doctype, *, company=None, user=None):
    """Return a validated additive filter or None; invalid configuration fails closed."""
    if not frappe.db.exists("DocType", "Widget Definition") or not frappe.db.exists("Widget Definition", key):
        return None
    values = frappe.db.get_value("Widget Definition", key,
        ["widget_type", "metric_source_doctype", "metric_filter_field", "metric_filter_operator",
         "metric_filter_source", "metric_filter_value"], as_dict=True)
    if not values or not values.metric_filter_field:
        return None
    if values.widget_type != "Metric" or values.metric_source_doctype != doctype:
        raise ValueError("Indicator source does not match its configured DocType")
    field = available_filter_fields(doctype).get(values.metric_filter_field)
    if not field:
        raise ValueError("Unsupported indicator filter field")
    operator = values.metric_filter_operator or "="
    source = values.metric_filter_source or "Fixed Value"
    if operator not in OPERATORS or source not in VALUE_SOURCES:
        raise ValueError("Unsupported indicator filter operator or value source")
    if source == "Current User":
        if field.fieldtype != "Link" or field.options != "User":
            raise ValueError("Current User requires a User Link field")
        value = user or frappe.session.user
    elif source == "Current Company":
        if field.fieldtype != "Link" or field.options != "Company":
            raise ValueError("Current Company requires a Company Link field")
        if not company:
            raise ValueError("Company must be selected for Current Company filter")
        value = company
    elif source == "Today":
        if field.fieldtype not in ("Date", "Datetime"):
            raise ValueError("Today requires a Date/Datetime field")
        value = nowdate()
    else:
        value = values.metric_filter_value
        if value is None or str(value).strip() == "":
            raise ValueError("A fixed filter value is required")
        if field.fieldtype in ("Int", "Check"):
            try:
                raw = str(value).strip()
                if raw not in ("0", "1") and field.fieldtype == "Check":
                    raise ValueError("Check filter must be 0 or 1")
                value = int(raw)
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Invalid integer filter value")
        elif field.fieldtype in ("Float", "Currency", "Percent"):
            try:
                value = float(value)
                if not isfinite(value):
                    raise ValueError("Non-finite numeric filter")
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Invalid numeric filter value")
        elif field.fieldtype in ("Date", "Datetime"):
            try:
                raw = str(value).strip()
                value = (date.fromisoformat(raw).isoformat() if field.fieldtype == "Date"
                         else datetime.fromisoformat(raw).strftime("%Y-%m-%d %H:%M:%S"))
            except (TypeError, ValueError, OverflowError):
                raise ValueError("Invalid ISO date filter value")
        elif field.fieldtype == "Select" and field.options and str(value) not in field.options.split("\n"):
            raise ValueError("Value is not among the permitted options")
        elif field.fieldtype == "Link" and not frappe.db.exists(field.options, value):
            raise ValueError("Linked filter value does not exist")
    if field.fieldtype in ("Int", "Float", "Currency", "Percent", "Date", "Datetime"):
        pass
    elif operator not in ("=", "!="):
        raise ValueError("Comparison operator not supported for this field type")
    return {field.fieldname: [operator, value]}


@frappe.whitelist()
def get_metric_filter_fields(widget_key):
    frappe.only_for("System Manager")
    from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
    definition = next((d for d in KPI_DEFINITIONS if d["key"] == widget_key), None)
    if not definition:
        return {"doctype": None, "fields": []}
    doctype = definition["doctype"]
    if not frappe.db.exists("DocType", doctype):
        return {"doctype": doctype, "fields": []}
    return {"doctype": doctype, "fields": [
        {"value": f.fieldname, "label": f.label, "type": f.fieldtype}
        for f in available_filter_fields(doctype).values()]}


def validate_metric_definition(doc):
    """Prevent saving filters for unknown KPI keys, wrong fields or unsupported values."""
    from qorg.qorg.experience.executive_brief import KPI_DEFINITIONS
    definition = next((d for d in KPI_DEFINITIONS if d["key"] == doc.widget_key), None)
    if not definition or doc.widget_type != "Metric":
        frappe.throw("Only registered Executive Brief indicators support this filter")
    if doc.metric_source_doctype != definition["doctype"]:
        frappe.throw("Indicator source must match the registered source")
    field = available_filter_fields(definition["doctype"]).get(doc.metric_filter_field)
    if not field:
        frappe.throw("Invalid indicator filter field")
    operator = doc.metric_filter_operator or "="
    source = doc.metric_filter_source or "Fixed Value"
    if operator not in OPERATORS or source not in VALUE_SOURCES:
        frappe.throw("Invalid indicator filter configuration")
    if field.fieldname in definition.get("filters", {}) or field.fieldname == "company":
        frappe.throw("Base and company filters cannot be overridden")
    if source == "Current User" and (field.fieldtype != "Link" or field.options != "User"):
        frappe.throw("Current User requires a User Link")
    if source == "Current Company" and (field.fieldtype != "Link" or field.options != "Company"):
        frappe.throw("Current Company requires a Company Link")
    if source == "Today" and field.fieldtype not in ("Date", "Datetime"):
        frappe.throw("Today requires a date field")
    if source == "Fixed Value" and not str(doc.metric_filter_value if doc.metric_filter_value is not None else "").strip():
        frappe.throw("Fixed Value is required")
    if field.fieldtype not in ("Int", "Float", "Currency", "Percent", "Date", "Datetime") and operator not in ("=", "!="):
        frappe.throw("Unsupported comparison for this field")
