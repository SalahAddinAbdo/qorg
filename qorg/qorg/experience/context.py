from __future__ import annotations

from collections import defaultdict
import frappe

CANDIDATE_MULTIPLIER = 5
MAX_CANDIDATES = 250


def candidate_limit(limit: int) -> int:
    return min(max(int(limit or 1) * CANDIDATE_MULTIPLIER, int(limit or 1)), MAX_CANDIDATES)


def readable_fields(doctype):
    """Native field-level read permissions, in addition to row permissions."""
    from frappe.model import get_permitted_fields
    return set(get_permitted_fields(doctype, user=frappe.session.user, permission_type="read", ignore_virtual=True))


def permission_safe_list(doctype, **kwargs):
    if not frappe.has_permission(doctype, "read"):
        return []
    needed = set(kwargs.get("fields") or ()) | set(kwargs.get("filters") or ())
    if not needed.issubset(readable_fields(doctype)):
        return []
    return frappe.get_list(doctype, **kwargs)


def project_company_map(projects) -> dict[str, str]:
    names = sorted({name for name in projects or () if name})
    if not names or not frappe.db.exists("DocType", "Project"): return {}
    return {row.name: row.company for row in permission_safe_list("Project", filters={"name": ["in", names]}, fields=["name", "company"], limit_page_length=len(names))}


def employee_company_map(employees) -> dict[str, str]:
    names = sorted({name for name in employees or () if name})
    if not names or not frappe.db.exists("DocType", "Employee"): return {}
    return {row.name: row.company for row in permission_safe_list("Employee", filters={"name": ["in", names]}, fields=["name", "company"], limit_page_length=len(names))}


def document_company_keys(rows, *, doctype_field: str, name_field: str, company: str | None) -> set[tuple[str, str]]:
    if not company: return {(row.get(doctype_field), row.get(name_field)) for row in rows}
    grouped = defaultdict(set)
    for row in rows:
        if row.get(doctype_field) and row.get(name_field): grouped[row.get(doctype_field)].add(row.get(name_field))
    permitted = set()
    for doctype, names in grouped.items():
        if not frappe.db.exists("DocType", doctype): continue
        meta = frappe.get_meta(doctype)
        link_field = "company" if meta.has_field("company") else "project" if meta.has_field("project") else "employee" if meta.has_field("employee") else None
        if not link_field: continue
        docs = permission_safe_list(doctype, filters={"name": ["in", sorted(names)]}, fields=["name", link_field], limit_page_length=len(names))
        if link_field == "company":
            permitted.update((doctype, row.name) for row in docs if row.company == company)
        elif link_field == "project":
            mapping = project_company_map(row.project for row in docs)
            permitted.update((doctype, row.name) for row in docs if mapping.get(row.project) == company)
        else:
            mapping = employee_company_map(row.employee for row in docs)
            permitted.update((doctype, row.name) for row in docs if mapping.get(row.employee) == company)
    return permitted
