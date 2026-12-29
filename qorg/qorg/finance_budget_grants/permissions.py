from __future__ import annotations
import frappe

PRIVILEGED_ROLES = {"System Manager", "Accounts Manager", "Financial Manager"}
READ_ROLES = PRIVILEGED_ROLES | {"Accounts User", "Projects Manager", "Projects User", "Budget User"}
# These are the actual native permissions of the Commitment Ledger.
LEDGER_ROLES = {"Procurement Manager", "Procurement Officer"}
WRITE_TYPES = {"write", "create", "submit", "cancel", "amend", "delete", "share", "import", "set_user_permissions"}
# These roles have explicit create/write DocPerm rows on these models.
# Do not elevate them to unrestricted finance managers.
SCOPED_EDITOR_ROLES = {"Budget Line": {"Accounts User"}, "Funding Agreement": {"Projects Manager"}}


def _roles(user):
    return set(frappe.get_roles(user))


def _values(user, doctype, target):
    rows = frappe.get_all("User Permission", filters={"user": user, "allow": doctype},
                          fields=["for_value", "apply_to_all_doctypes", "applicable_for"])
    return {row.for_value for row in rows if row.apply_to_all_doctypes or not row.applicable_for or row.applicable_for == target}


def _context(doctype, user):
    roles = _roles(user)
    privileged = PRIVILEGED_ROLES | (LEDGER_ROLES if doctype == "Commitment Ledger" else set())
    return roles, privileged, _values(user, "Company", doctype), _values(user, "Project", doctype)


def finance_document_query(doctype, user=None):
    user = user or frappe.session.user
    if user == "Administrator" or "System Manager" in _roles(user):
        return ""
    roles, privileged, companies, projects = _context(doctype, user)
    if not roles & (READ_ROLES | privileged):
        return "1=0"
    meta = frappe.get_meta(doctype)
    table = f"`tab{doctype}`"
    conditions = []
    if companies:
        values = ",".join(frappe.db.escape(x) for x in sorted(companies))
        if meta.has_field("company"):
            conditions.append(f"{table}.`company` in ({values})")
        elif meta.has_field("project"):
            conditions.append(f"{table}.`project` in (select name from `tabProject` where company in ({values}))")
        else:
            return "1=0"
    if projects:
        if not meta.has_field("project"):
            return "1=0"
        values = ",".join(frappe.db.escape(x) for x in sorted(projects))
        conditions.append(f"{table}.`project` in ({values})")
    return " and ".join(conditions) or ("" if roles & privileged else "1=0")


def finance_document_permission(doc, user=None, permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    user = user or frappe.session.user
    if user == "Administrator" or "System Manager" in _roles(user):
        return True
    roles, privileged, companies, projects = _context(doc.doctype, user)
    if permission_type in WRITE_TYPES and not roles & privileged:
        if (permission_type not in {"write", "create"} or
            not roles & SCOPED_EDITOR_ROLES.get(doc.doctype, set()) or not (companies or projects)):
            return False
    if not roles & (READ_ROLES | privileged):
        return False
    if not companies and not projects:
        return bool(roles & privileged)
    def in_scope(record):
        project = record.get("project")
        if projects and project not in projects:
            return False
        company = record.get("company") if doc.meta.has_field("company") else (
            frappe.db.get_value("Project", project, "company") if project else None)
        return not companies or company in companies

    if not in_scope(doc):
        return False
    if permission_type in WRITE_TYPES and doc.name and not doc.is_new():
        fields = [field for field in ("project", "company") if doc.meta.has_field(field)]
        stored = frappe.db.get_value(doc.doctype, doc.name, fields, as_dict=True) if fields else None
        if not stored or not in_scope(stored):
            return False
    return True


def funding_agreement_query(user=None):
    return finance_document_query("Funding Agreement", user)


def funding_agreement_permission(doc, user=None, permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    return finance_document_permission(doc, user, permission_type)


def budget_transfer_audit_query(user=None):
    return finance_document_query("Budget Transfer Audit", user)


def budget_transfer_audit_permission(doc, user=None, permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    if permission_type not in (None, "read", "select", "print", "email", "report", "export"):
        return False
    return finance_document_permission(doc, user, permission_type)


def budget_line_query(user=None):
    return finance_document_query("Budget Line", user)


def commitment_ledger_query(user=None):
    return finance_document_query("Commitment Ledger", user)


def commitment_entry_query(user=None):
    # Compatibility only; child-row access is governed by the parent ledger.
    return finance_document_query("Commitment Entry", user)


def project_closure_query(user=None):
    from qorg.qorg.project_management.permissions import project_closure_query as project_query
    return project_query(user)
