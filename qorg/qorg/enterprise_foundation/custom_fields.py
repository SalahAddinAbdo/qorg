from __future__ import annotations

from copy import deepcopy

from frappe.custom.doctype.custom_field.custom_field import (
    create_custom_fields as frappe_create_custom_fields,
)


def mark_app_owned(definitions: dict | None) -> dict:
    """Mark every Custom Field provisioned by QOrg as app-owned/system-generated.

    The copy prevents mutation of constants reused by provisioners. Frappe still
    stores these rows in `tabCustom Field` because the parent DocType is standard,
    but the records are protected and identified as QOrg-managed rather than as
    ad-hoc fields created from Customize Form.
    """
    managed = deepcopy(definitions or {})
    for rows in managed.values():
        for row in rows or []:
            row["module"] = "QOrg"
            row["is_system_generated"] = 1
    return managed


def create_custom_fields(definitions: dict | None, update: bool = True):
    return frappe_create_custom_fields(mark_app_owned(definitions), update=update)


def initialize_single_defaults(doctype: str, definitions: list[dict]) -> dict:
    """Persist declared defaults for missing Single values without overwriting choices.

    `tabSingles` row existence distinguishes an uninitialized Check from an
    administrator-saved zero. Only fields with a declared non-empty default are
    considered. Existing rows, including 0/false and intentionally blank fields
    without defaults, are never changed.
    """
    import frappe

    if not frappe.db.exists("DocType", doctype) or not frappe.get_meta(doctype).issingle:
        return {"updated": False, "fields": []}

    meta = frappe.get_meta(doctype)
    changed = []
    for definition in definitions or []:
        fieldname = definition.get("fieldname")
        default = definition.get("default")
        if (
            not fieldname
            or default in (None, "")
            or definition.get("fieldtype") in {"Section Break", "Column Break", "Tab Break", "HTML"}
            or not meta.has_field(fieldname)
        ):
            continue

        # `tabSingles` is a key/value table without standard Document columns
        # such as `creation`. The generic ORM lookup for this special table in
        # Frappe v16 adds an ORDER BY creation clause and fails on MariaDB.
        # Query the physical table directly and distinguish row absence from an
        # administrator-saved blank/zero value.
        existing_rows = frappe.db.sql(
            """
            select `value`
            from `tabSingles`
            where `doctype` = %s and `field` = %s
            limit 1
            """,
            (doctype, fieldname),
            as_dict=True,
        )
        if existing_rows:
            continue

        frappe.db.set_single_value(doctype, fieldname, default)
        changed.append(fieldname)

    if changed:
        frappe.clear_cache(doctype=doctype)
    return {"updated": bool(changed), "fields": changed}


def initialize_all_qorg_single_defaults() -> dict:
    """Initialize missing defaults for every QOrg-owned field on Single DocTypes."""
    import frappe

    rows = frappe.get_all(
        "Custom Field",
        filters={"module": "QOrg", "is_system_generated": 1},
        fields=["dt", "fieldname", "fieldtype", "default"],
        order_by="dt asc, idx asc",
        limit_page_length=0,
    )
    grouped = {}
    for row in rows:
        if row.default in (None, ""):
            continue
        grouped.setdefault(row.dt, []).append(dict(row))

    results = {}
    for doctype, definitions in grouped.items():
        if frappe.db.exists("DocType", doctype) and frappe.get_meta(doctype).issingle:
            result = initialize_single_defaults(doctype, definitions)
            if result["updated"]:
                results[doctype] = result["fields"]
    return {"ok": True, "updated": results}


def bootstrap_single_defaults_once(
    doctype: str,
    definitions: list[dict],
    *,
    marker_field: str,
    version: int = 1,
    uninitialized_fields: tuple[str, ...] = (),
) -> dict:
    """Apply declared defaults once to a legacy, wholly uninitialized Single.

    New fields are handled by ``initialize_single_defaults``. This bootstrap is
    only for legacy sites where Custom Fields already created zero/blank rows
    before QOrg persisted operational defaults. It never rewrites a site after
    the version marker is stored. A site is considered legacy-uninitialized
    only when every supplied master field is false/zero.
    """
    import frappe
    from frappe.utils import cint

    initialize_single_defaults(doctype, definitions)
    current_version = cint(frappe.db.get_single_value(doctype, marker_field) or 0)
    if current_version >= version:
        return {"updated": False, "bootstrapped": False, "fields": []}

    should_bootstrap = bool(uninitialized_fields) and all(
        not cint(frappe.db.get_single_value(doctype, fieldname) or 0)
        for fieldname in uninitialized_fields
    )
    changed = []
    if should_bootstrap:
        meta = frappe.get_meta(doctype)
        for definition in definitions or []:
            fieldname = definition.get("fieldname")
            default = definition.get("default")
            if (
                not fieldname
                or fieldname == marker_field
                or default in (None, "")
                or definition.get("fieldtype") in {"Section Break", "Column Break", "Tab Break", "HTML"}
                or not meta.has_field(fieldname)
            ):
                continue
            frappe.db.set_single_value(doctype, fieldname, default)
            changed.append(fieldname)

    frappe.db.set_single_value(doctype, marker_field, version)
    frappe.clear_cache(doctype=doctype)
    return {
        "updated": bool(changed),
        "bootstrapped": should_bootstrap,
        "fields": changed,
        "version": version,
    }
