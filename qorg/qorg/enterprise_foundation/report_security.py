"""Permission-aware scopes for SQL-backed reports.

Only trusted, code-defined table aliases are used as SQL identifiers. Values
are passed separately to the database. Never use this in posting engines:
those must reconcile the complete ledger, not the current user's view.
"""
import frappe
from frappe import _


def visible_companies(requested=None):
    allowed = set(frappe.get_list("Company", pluck="name", limit_page_length=0))
    requested = set(requested or ())
    if requested - allowed:
        frappe.throw(_("One or more selected Companies are not permitted."), frappe.PermissionError)
    return sorted(requested or allowed)


def require_company(company):
    if not company:
        frappe.throw(_("Company is required."))
    visible_companies([company])
    return company


def readable_names(doctype, filters=None):
    """Apply native role, user permission and query-condition restrictions."""
    if not frappe.has_permission(doctype, "read"):
        frappe.throw(_("Not permitted to read {0}.").format(doctype), frappe.PermissionError)
    return tuple(frappe.get_list(doctype, filters=filters or {}, pluck="name", limit_page_length=0))


def parent_condition(doctype, alias, params, filters=None, key=None):
    key = key or "qorg_readable_" + alias
    names = readable_names(doctype, filters)
    if not names:
        return "1=0"
    params[key] = names
    column = alias + ".name" if alias else "name"
    return f"{column} in %({key})s"


def append_parent_scope(conditions, values, doctype, alias, filters=None):
    """Same scope for existing positional-param SQL."""
    names = readable_names(doctype, filters)
    if names:
        conditions.append(f"{alias}.name in %s")
        values.append(names)
    else:
        conditions.append("1=0")


def company_parent_condition(doctype, alias, params, filters, extra_filters=None):
    """Scope SQL parent rows to readable names AND permitted companies."""
    companies = visible_companies([filters.get("company")] if filters.get("company") else None)
    if not companies:
        return "1=0"
    where = dict(extra_filters or {})
    where["company"] = ["in", companies]
    return parent_condition(doctype, alias, params, where)


def optional_readable_rows(doctype, **kwargs):
    """Read an optional related source using native list permissions.

    This is for cross-DocType reports, not authorization for their primary
    dataset. Omit inaccessible secondary sources without failing the report.
    """
    if not frappe.has_permission(doctype, "read"):
        return []
    try:
        return frappe.get_list(doctype, **kwargs)
    except frappe.PermissionError:
        return []
