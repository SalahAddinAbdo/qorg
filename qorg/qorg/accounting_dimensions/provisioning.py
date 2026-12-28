"""Ensure the native Budget Line accounting dimension is ready before posting."""
from __future__ import annotations

import frappe

DIMENSION = "Budget Line"
FIELDNAME = "budget_line"


def provision_budget_line_dimension():
    """Reconcile the native definition and missing fields synchronously.

    ERPNext normally creates dimension fields in an after-commit queue job.
    A fresh installation or migration without an active worker must not expose
    a dimension to GL/Budget validation before its physical columns exist.
    Preserve existing dimension defaults, disabled state and custom fields.
    """
    if not all(frappe.db.exists("DocType", dt) for dt in ("Accounting Dimension", DIMENSION)):
        return

    from erpnext.accounts.doctype.accounting_dimension.accounting_dimension import (
        get_doctypes_with_dimensions,
        make_dimension_in_accounting_doctypes,
    )
    from frappe.custom.doctype.property_setter.property_setter import make_property_setter

    name = frappe.db.get_value("Accounting Dimension", {"document_type": DIMENSION}, "name")
    if name:
        dimension = frappe.get_doc("Accounting Dimension", name)
    else:
        dimension = frappe.get_doc({
            "doctype": "Accounting Dimension",
            "document_type": DIMENSION,
            "label": DIMENSION,
            "fieldname": FIELDNAME,
            "disabled": 0,
        }).insert(ignore_permissions=True)

    if dimension.disabled:
        return
    if dimension.fieldname != FIELDNAME:
        frappe.throw(frappe._("Budget Line accounting dimension must use the fieldname budget_line. Review the existing dimension before continuing."))

    doctypes = list(dict.fromkeys(dt for dt in get_doctypes_with_dimensions()
                                 if frappe.db.exists("DocType", dt)))
    missing = []
    for doctype in doctypes:
        field = frappe.get_meta(doctype, cached=False).get_field(FIELDNAME)
        if not field:
            missing.append(doctype)
        elif field.fieldtype != "Link" or field.options != DIMENSION:
            frappe.throw(frappe._("The existing field {0}.{1} conflicts with the Budget Line accounting dimension.").format(doctype, FIELDNAME))

    if missing:
        # Do not call this for already provisioned models. ERPNext otherwise
        # queues the same operation; its native field creation is idempotent.
        make_dimension_in_accounting_doctypes(doc=dimension, doclist=missing)

    for doctype in doctypes:
        meta = frappe.get_meta(doctype, cached=False)
        field = meta.get_field(FIELDNAME)
        if not field:
            frappe.throw(frappe._("Budget Line accounting dimension field is missing on {0}.").format(doctype))
        if not (meta.issingle or meta.is_virtual or field.is_virtual):
            if not frappe.db.has_column(doctype, FIELDNAME):
                # Use Frappe's standard schema updater; never manipulate columns
                # directly or change stored dimension values.
                frappe.db.updatedb(doctype)
                if not frappe.db.has_column(doctype, FIELDNAME):
                    frappe.throw(frappe._("Budget Line accounting dimension column is missing on {0}.").format(doctype))

    # An existing Budget field may predate its budget_against Select option.
    # Preserve all other choices and avoid adding the same option repeatedly.
    if "Budget" in doctypes:
        selector = frappe.get_meta("Budget", cached=False).get_field("budget_against")
        if selector:
            options = (selector.options or "").split("\n")
            if options.count(DIMENSION) != 1:
                # The native helper may append the choice when repairing a
                # missing field whose selector already contained the choice.
                normalized = []
                for option in options:
                    if option != DIMENSION or DIMENSION not in normalized:
                        normalized.append(option)
                if DIMENSION not in normalized:
                    normalized.append(DIMENSION)
                make_property_setter("Budget", "budget_against", "options",
                                     "\n".join(normalized), "Text")
                frappe.clear_cache(doctype="Budget")

    return dimension.name
