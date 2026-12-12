"""Read-only recent completed assignments from native Frappe ToDo."""
from __future__ import annotations

import frappe
from frappe.utils import strip_html
from qorg.qorg.experience.context import document_company_keys


def get_recent_activity(*, user, company=None, limit=8):
    if user != frappe.session.user or user == "Guest":
        frappe.throw("Access denied", frappe.PermissionError)
    if not frappe.db.exists("DocType", "ToDo") or not frappe.has_permission("ToDo", "read"):
        return []
    limit = max(1, min(20, int(limit or 8)))
    rows = frappe.get_list("ToDo", filters={"allocated_to": user, "status": "Closed"},
        fields=["name", "description", "modified", "reference_type", "reference_name"],
        order_by="modified desc", limit_page_length=limit * 3)
    allowed = document_company_keys(rows, doctype_field="reference_type",
        name_field="reference_name", company=company) if company else None
    items = []
    for row in rows:
        reference = row.reference_type and row.reference_name
        if company and (not reference or (row.reference_type, row.reference_name) not in allowed):
            continue
        route = ["List", "ToDo"]
        if reference:
            if not frappe.db.exists("DocType", row.reference_type):
                continue
            if not frappe.has_permission(row.reference_type, "read", doc=row.reference_name):
                continue
            route = ["Form", row.reference_type, row.reference_name]
        items.append({"label": strip_html(row.description or row.reference_name or row.name),
                      "completed_at": row.modified, "route": route})
        if len(items) >= limit:
            break
    return items
