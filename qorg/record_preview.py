"""Read-only, permission-aware record summary for Desk List View.

No permission bypass, writes, or independent preview settings.
"""

import frappe
from frappe import _
from frappe.model import get_permitted_fields

MAX_FIELDS = 80
MAX_TABLES = 12
MAX_ROWS = 20
MAX_COLUMNS = 8
SKIP_TYPES = {
    "Password", "HTML", "Button", "Code", "Text Editor", "Markdown Editor",
    "Attach", "Attach Image", "Signature", "Image", "Geolocation", "JSON",
    "Fold", "Heading",
}
TABLE_TYPES = {"Table", "Table MultiSelect"}


def _permitted(doctype, parenttype=None):
    return set(get_permitted_fields(doctype, parenttype=parenttype, permission_type="read"))


def _visible_fields(meta, permitted):
    for field in meta.fields:
        if not field.fieldname or field.fieldname not in permitted:
            continue
        if field.hidden or field.fieldtype in SKIP_TYPES:
            continue
        yield field


def _text(value):
    if value is None:
        return ""
    return str(value)[:500]


@frappe.whitelist()
@frappe.read_only()
def get_record_preview(doctype, name):
    if not isinstance(doctype, str) or not isinstance(name, str) or not doctype or not name:
        frappe.throw(_("Invalid document reference"))
    meta = frappe.get_meta(doctype)
    if meta.issingle or meta.istable:
        frappe.throw(_("Preview is not available for this document type"))
    # Check access before loading document contents, including user permissions and shares.
    if not frappe.has_permission(doctype, "read", doc=name):
        frappe.throw(_("Not permitted"), frappe.PermissionError)
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")
    permitted = _permitted(doctype)
    fields = []
    tables = []
    for df in meta.fields:
        if df.fieldtype in {"Section Break", "Tab Break", "Column Break"}:
            # Layout markers contain no values and reveal no protected field contents.
            if not df.hidden:
                fields.append({"fieldtype": df.fieldtype, "label": _(df.label or "")})
            continue
        if df.hidden or df.fieldtype in SKIP_TYPES:
            continue
        # Frappe's permitted-field listing may omit Table DocFields. A level-0
        # table belongs to the already read-authorized parent document; higher
        # permission levels must still be present in the permitted field list.
        if df.fieldtype in TABLE_TYPES:
            if int(df.permlevel or 0) != 0 and df.fieldname not in permitted:
                continue
            if len(tables) >= MAX_TABLES or not df.options:
                continue
            child_meta = frappe.get_meta(df.options)
            # Child rows inherit parent access; the parent table field was checked above.
            # Apply child field-level permissions without requiring a standalone child DocType role.
            child_permitted = _permitted(df.options, parenttype=doctype)
            # Child rows inherit read access from the permitted parent table field.
            # Level-0 child fields do not require an independent child DocType role.
            # Elevated permission levels still require an explicit permitted-field result.
            available_columns = [
                f for f in child_meta.fields
                if f.fieldname and not f.hidden and f.fieldtype not in SKIP_TYPES
                and f.fieldtype not in TABLE_TYPES | {"Section Break", "Column Break", "Tab Break"}
                and (int(f.permlevel or 0) == 0 or f.fieldname in child_permitted)
            ]
            # Match the Frappe child-grid column preference. Preserve metadata
            # order within each priority group, without disclosing hidden fields.
            grid_columns = [f for f in available_columns if f.in_list_view]
            preview_columns = [f for f in available_columns if f.in_preview and f not in grid_columns]
            remaining_columns = [f for f in available_columns if f not in grid_columns and f not in preview_columns]
            child_columns = (grid_columns + preview_columns + remaining_columns)[:MAX_COLUMNS]
            if not child_columns:
                continue
            rows = doc.get(df.fieldname) or []
            # Summary preview must not render empty tables.
            if not rows:
                continue
            fields.append({"fieldtype": "Table", "fieldname": df.fieldname, "label": _(df.label or df.fieldname)})
            tables.append({
                "fieldname": df.fieldname,
                "label": _(df.label),
                "count": len(rows),
                "columns": [{"label": _(col.label), "fieldtype": col.fieldtype,
                             "options": col.options if col.fieldtype in {"Link", "Dynamic Link", "Currency", "Date", "Datetime", "Time", "Int", "Float", "Percent", "Check"} else None} for col in child_columns],
                "child_doctype": df.options,
                "parent_doctype": doctype,
                "parent_name": doc.name,
                "docstatus": int(doc.docstatus or 0),
                "row_layout": [
                    {"fieldtype": col.fieldtype, "fieldname": col.fieldname,
                     "label": _(col.label or col.fieldname or ""),
                     "options": col.options if col.fieldtype in
                     {"Link", "Dynamic Link", "Select", "Currency", "Date", "Datetime", "Time"} else None,
                     "value_field": col.fieldname if col.fieldtype not in
                     {"Section Break", "Column Break", "Tab Break"} else None}
                    for col in child_meta.fields
                    if not col.hidden and (
                        col.fieldtype in {"Section Break", "Column Break", "Tab Break"}
                        or (col.fieldname and (int(col.permlevel or 0) == 0 or col.fieldname in child_permitted)
                            and col.fieldtype in {"Data", "Read Only", "Link", "Dynamic Link", "Select",
                              "Date", "Datetime", "Time", "Currency", "Float", "Int", "Percent",
                              "Check", "Text", "Small Text", "Long Text"}))
                ],
                "native_fields": [
                    {"fieldname": col.fieldname, "label": _(col.label or col.fieldname),
                     "fieldtype": col.fieldtype, "options": col.options if col.fieldtype in
                     {"Link", "Dynamic Link", "Currency", "Select", "Date", "Datetime", "Time", "Int", "Float", "Percent", "Check"} else None,
                     "in_list_view": int(bool(col.in_list_view)), "read_only": 1,
                     "columns": int(col.columns or 1)}
                    for col in available_columns
                    if col.fieldtype in {"Data", "Read Only", "Link", "Dynamic Link", "Select", "Date", "Datetime", "Time", "Currency", "Float", "Int", "Percent", "Check", "Text", "Small Text", "Long Text"}
                ],
                "native_rows": [
                    dict({"doctype": df.options, "name": row.name, "idx": row.idx,
                          "parent": doc.name, "parenttype": doctype, "parentfield": df.fieldname},
                         **{col.fieldname: row.get(col.fieldname) for col in available_columns
                            if col.fieldtype in {"Data", "Read Only", "Link", "Dynamic Link", "Select", "Date", "Datetime", "Time", "Currency", "Float", "Int", "Percent", "Check", "Text", "Small Text", "Long Text"}})
                    for row in rows[:MAX_ROWS]
                ],
                "rows": [[{"value": _text(row.get(col.fieldname)),
                           "link_doctype": _text(row.get(col.options)) if col.fieldtype == "Dynamic Link" and col.options else None}
                          for col in child_columns] for row in rows[:MAX_ROWS]],
            })
            continue
        if df.fieldname not in permitted:
            continue
        if sum("value" in item for item in fields) >= MAX_FIELDS:
            continue
        value = doc.get(df.fieldname)
        if isinstance(value, (list, dict)):
            continue
        fields.append({
            "label": _(df.label),
            "description": _(df.description) if df.description else "",
            "reqd": bool(df.reqd),
            "value": _text(value),
            "fieldtype": df.fieldtype,
            "options": df.options if df.fieldtype in {"Link", "Dynamic Link", "Currency", "Date", "Datetime", "Time", "Int", "Float", "Percent", "Check"} else None,
            "link_doctype": _text(doc.get(df.options)) if df.fieldtype == "Dynamic Link" and df.options else None,
        })
    title_field = meta.title_field
    title = doc.get(title_field) if title_field and title_field in permitted else None
    return {
        "doctype": doctype,
        "name": doc.name,
        "title": _text(title or doc.name),
        "fields": fields,
        "tables": tables,
        "can_print": bool(frappe.has_permission(doctype, "print", doc=doc)),
    }
