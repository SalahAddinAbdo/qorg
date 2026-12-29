"""Keep the allocation company's list and document scopes consistent."""
import frappe

MANAGERS = {"System Manager", "Accounts Manager", "Shared Cost Allocation Manager"}
WRITE_TYPES = {"write", "submit", "cancel", "amend", "delete", "share", "import", "set_user_permissions"}


def _company_scope(doctype, user):
    if user == "Administrator" or MANAGERS.intersection(frappe.get_roles(user)):
        # Native DocPerm and User Permission restrictions still apply.
        return None
    rows = frappe.get_all("User Permission", filters={"user": user, "allow": "Company"},
                          fields=["for_value", "apply_to_all_doctypes", "applicable_for"])
    return {row.for_value for row in rows
            if row.apply_to_all_doctypes or not row.applicable_for or row.applicable_for == doctype}


def _query(doctype, user=None):
    companies = _company_scope(doctype, user or frappe.session.user)
    if companies is None:
        return ""
    if not companies:
        return "1=0"
    values = ",".join(frappe.db.escape(x) for x in sorted(companies))
    return f"`tab{doctype}`.`company` in ({values})"


def allocation_query(user=None):
    return _query("Shared Cost Allocation Run", user)


def rule_query(user=None):
    return _query("Shared Cost Allocation Rule", user)


def allocation_permission(doc, user=None, permission_type=None, ptype=None):
    """Limit direct access as well as lists; native role permissions remain authoritative."""
    user = user or frappe.session.user
    permission_type = ptype or permission_type
    companies = _company_scope(doc.doctype, user)
    if companies is None:
        return True
    if not companies:
        return False
    company = doc.get("company")
    if permission_type == "create" and not company and doc.is_new():
        # A new form may not yet have selected the mandatory company.
        return True
    if company not in companies:
        return False
    if permission_type in WRITE_TYPES and doc.name and not doc.is_new():
        return frappe.db.get_value(doc.doctype, doc.name, "company") in companies
    return True


def require_rule_company(company):
    """Authorize a company selected in the rule form before returning its defaults or vouchers."""
    user = frappe.session.user
    companies = _company_scope("Shared Cost Allocation Rule", user)
    if (not company or not frappe.has_permission("Shared Cost Allocation Rule", "read")
            or (companies is not None and company not in companies)
            or not frappe.db.exists("Company", company)
            or not frappe.has_permission("Company", "select", doc=company)):
        frappe.throw(frappe._("Company is not permitted for shared cost allocation."), frappe.PermissionError)
    return company
