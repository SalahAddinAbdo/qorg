from __future__ import annotations
import frappe


def can_read_doctype(doctype):
    return bool(frappe.db.exists("DocType", doctype) and frappe.has_permission(doctype, "read"))


def can_read_document(doctype, name):
    return can_read_doctype(doctype) and frappe.has_permission(doctype, "read", name)
