"""Metadata-validated, advisory applicability rules for managed journeys.

Only simple scalar fields of the journey root document are supported. Unknown
or inaccessible values never silently become an affirmative match.
"""
from __future__ import annotations

from decimal import Decimal, InvalidOperation

import frappe
from frappe import _

ALLOWED_TYPES = {"Data", "Select", "Link", "Check", "Int", "Float", "Currency", "Percent", "Date", "Datetime"}
OPERATORS = {"Equals", "Not Equals", "In", "Not In", "Is Set", "Is Not Set", "Greater Than", "Greater Than or Equal", "Less Than", "Less Than or Equal"}
ORDER_OPERATORS = {"Greater Than", "Greater Than or Equal", "Less Than", "Less Than or Equal"}
NUMERIC_TYPES = {"Int", "Float", "Currency", "Percent"}
# Virtual fields reuse the existing condition row; no additional settings.
VIRTUAL_FIELDS = {"items.item_code": ("Link", "Item"), "items.is_fixed_asset": ("Check", None)}


def _meta_field(doctype, fieldname):
    if not doctype or not fieldname or fieldname in {"name", "owner", "modified_by"}:
        return None
    if fieldname in VIRTUAL_FIELDS and doctype == "Material Request":
        from types import SimpleNamespace
        fieldtype, options = VIRTUAL_FIELDS[fieldname]
        return SimpleNamespace(fieldtype=fieldtype, options=options, fieldname=fieldname)
    meta = frappe.get_meta(doctype)
    df = meta.get_field(fieldname)
    return df if df and df.fieldtype in ALLOWED_TYPES else None


def _values(text, multiple=False):
    if text is None:
        return []
    values = [part.strip() for part in str(text).split(",")] if multiple else [str(text).strip()]
    return [value for value in values if value != ""]


def _coerce(value, df):
    if value is None or value == "":
        return None
    if df.fieldtype in NUMERIC_TYPES or df.fieldtype == "Check":
        try:
            return Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise ValueError("Invalid numeric condition value")
    if df.fieldtype in {"Date", "Datetime"}:
        from datetime import date, datetime
        try:
            return (datetime.fromisoformat(str(value).replace("Z", "+00:00")) if df.fieldtype == "Datetime"
                    else date.fromisoformat(str(value)))
        except ValueError:
            raise ValueError("Invalid date condition value")
    return str(value).strip()


def _validate_value(df, value):
    if df.fieldtype == "Select" and df.options:
        if value not in [line.strip() for line in df.options.splitlines() if line.strip()]:
            raise ValueError("Value is not an available Select option")
    if df.fieldtype == "Check" and value not in {"0", "1"}:
        raise ValueError("Check values must be 0 or 1")
    if df.fieldtype == "Link" and value and not frappe.db.exists(df.options, value):
        raise ValueError("Linked value does not exist")
    _coerce(value, df)


def validate_applicability_rules(journey):
    root = journey.reference_document_type
    rules = journey.get("applicability_rules") or []
    if not rules:
        return
    if journey.get("applicability_mode") not in (None, "", "All", "Any"):
        frappe.throw(_("Condition Matching must be All or Any."))
    for row in rules:
        df = _meta_field(root, row.source_field)
        if not df:
            frappe.throw(_("Applicability field {0} is not a supported scalar field in {1}.").format(row.source_field, root))
        if row.operator not in OPERATORS:
            frappe.throw(_("Unsupported applicability comparison: {0}.").format(row.operator))
        if row.operator in ORDER_OPERATORS and df.fieldtype not in NUMERIC_TYPES | {"Date", "Datetime"}:
            frappe.throw(_("Ordering comparisons require a numeric or date field."))
        if row.operator in {"Is Set", "Is Not Set"}:
            continue
        values = _values(row.expected_value, row.operator in {"In", "Not In"})
        if not values:
            frappe.throw(_("Enter an expected value for {0}.").format(row.source_field))
        for value in values:
            try:
                _validate_value(df, value)
            except ValueError as exc:
                frappe.throw(_("Invalid condition for {0}: {1}").format(row.source_field, str(exc)))


def _compare(actual, rule, df):
    operator = rule["operator"]
    if operator == "Is Set": return actual not in (None, "")
    if operator == "Is Not Set": return actual in (None, "")
    if actual in (None, ""): return None
    try:
        left = _coerce(actual, df)
        expected = [_coerce(value, df) for value in _values(rule.get("expected_value"), operator in {"In", "Not In"})]
        if not expected: return None
        if operator == "Equals": return left == expected[0]
        if operator == "Not Equals": return left != expected[0]
        if operator == "In": return left in expected
        if operator == "Not In": return left not in expected
        if operator == "Greater Than": return left > expected[0]
        if operator == "Greater Than or Equal": return left >= expected[0]
        if operator == "Less Than": return left < expected[0]
        if operator == "Less Than or Equal": return left <= expected[0]
    except (ValueError, TypeError, InvalidOperation):
        return None
    return None


def _evaluate_item_rule(doc, rule, df):
    """Match any Material Request item; missing or inaccessible values remain unknown."""
    if doc.doctype != "Material Request": return None
    rows = doc.get("items") or []
    if not rows: return None
    outcomes = []
    for row in rows:
        code = row.get("item_code")
        if not code:
            outcomes.append(None)
            continue
        if rule["source_field"] == "items.item_code":
            actual = code
        else:
            if not frappe.has_permission("Item", "read", code):
                outcomes.append(None)
                continue
            actual = frappe.db.get_value("Item", code, "is_fixed_asset")
        outcomes.append(_compare(actual, rule, df))
    return True if True in outcomes else False if all(x is False for x in outcomes) else None


def _evaluate_rule(doc, rule):
    df = _meta_field(doc.doctype, rule.get("source_field"))
    if not df or rule.get("operator") not in OPERATORS:
        return None
    fieldname = rule["source_field"]
    if fieldname in VIRTUAL_FIELDS:
        return _evaluate_item_rule(doc, rule, df)
    return _compare(doc.get(fieldname), rule, df)


def evaluate_applicability(doc, definition, connected=None):
    rules = list(definition.get("applicability_rules") or [])
    if not rules:
        return {"status": "candidate", "reason": "No applicability conditions configured", "matched": 0, "total": 0}
    root = definition.get("root_doctype")
    if root and doc.doctype != root:
        from qorg.qorg.experience.journey_verified_links import resolve_verified_chain
        if connected is None:
            connected = resolve_verified_chain(doc, definition.get("stages") or [])
        roots = connected.get(root) or []
        if len(roots) != 1 or not frappe.has_permission(root, "read", roots[0]):
            return {"status": "candidate", "reason": "Root document not uniquely verified", "matched": 0, "total": len(rules)}
        doc = frappe.get_doc(root, roots[0])
    results = [_evaluate_rule(doc, rule) for rule in rules]
    mode = definition.get("applicability_mode") or "All"
    if mode == "All":
        match = all(result is True for result in results)
        reject = any(result is False for result in results)
    else:
        match = any(result is True for result in results)
        reject = all(result is False for result in results)
    status = "applicable" if match else "not_applicable" if reject else "candidate"
    return {"status": status, "reason": "Conditions evaluated" if status != "candidate" else "Some condition values are unavailable", "matched": sum(result is True for result in results), "total": len(rules)}
