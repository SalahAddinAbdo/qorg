"""Native Frappe v16 link permission scope, including tree descendants.

An empty set means no applicable native restriction for this link type;
individual domain controllers may intentionally require explicit scope.
"""
def allowed_link_values(user, link_doctype, target_doctype):
    from frappe.permissions import get_allowed_docs_for_doctype, get_user_permissions

    rows = get_user_permissions(user).get(link_doctype) or []
    return {name for name in get_allowed_docs_for_doctype(rows, target_doctype) if name}
