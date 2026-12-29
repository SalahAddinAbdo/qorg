"""Keep payroll list and record scope aligned with native User Permissions."""
import frappe
from qorg.qorg.enterprise_foundation.user_scope import allowed_link_values

PRIVILEGED = {"System Manager", "Payroll Manager", "Accounts Manager"}
READ_ONLY = {"Auditor"}
AGGREGATE_ROLES = {"Grant Manager", "Projects Manager"}
READ_TYPES = {"read", "select", "report", "print"}
WRITE_TYPES = {"write", "create", "submit", "cancel", "amend", "delete", "share", "import", "set_user_permissions"}


def _roles(user=None):
    return set(frappe.get_roles(user or frappe.session.user))


def _employee(user):
    return frappe.db.get_value("Employee", {"user_id":user}, "name")


def _companies(user, doctype):
    return allowed_link_values(user, "Company", doctype)


def _company_condition(dt,user):
    companies = _companies(user, dt)
    return "" if not companies else f"`tab{dt}`.`company` in ({','.join(frappe.db.escape(x) for x in sorted(companies))})"


def _and(*conditions):
    return " and ".join(x for x in conditions if x)


def _employee_condition(dt,user):
    employee = _employee(user)
    return f"`tab{dt}`.`employee`={frappe.db.escape(employee)}" if employee else "1=0"


def _scope(doc,user,ptype):
    companies = _companies(user, doc.doctype)
    if not companies:
        return True
    if ptype == "create" and doc.is_new() and not doc.get("company"):
        return True
    if doc.get("company") not in companies:
        return False
    if ptype in WRITE_TYPES and doc.name and not doc.is_new():
        return frappe.db.get_value(doc.doctype, doc.name, "company") in companies
    return True


def payroll_run_query(user=None):
    user=user or frappe.session.user
    roles=_roles(user)
    if user=="Administrator": return ""
    if roles & (PRIVILEGED | READ_ONLY | {"HR Manager"} | AGGREGATE_ROLES):
        return _company_condition("Payroll Allocation Run",user)
    return "1=0"


def plan_query(user=None):
    user=user or frappe.session.user
    roles=_roles(user)
    if user=="Administrator": return ""
    scope=_company_condition("Workforce Funding Plan",user)
    if roles & (PRIVILEGED | {"HR Manager"} | READ_ONLY): return scope
    return _and(scope,_employee_condition("Workforce Funding Plan",user))


def policy_query(user=None):
    user=user or frappe.session.user
    if user=="Administrator": return ""
    if _roles(user) & (PRIVILEGED | {"HR Manager","Grant Manager"} | READ_ONLY):
        return _company_condition("Payroll Cost Policy",user)
    return "1=0"


def effort_query(user=None):
    user=user or frappe.session.user
    if user=="Administrator": return ""
    scope=_company_condition("Monthly Effort Certification",user)
    if _roles(user) & (PRIVILEGED | {"HR Manager","Projects Manager"} | READ_ONLY): return scope
    return _and(scope,_employee_condition("Monthly Effort Certification",user))


def has_payroll_run_permission(doc,ptype="read",user=None):
    user=user or frappe.session.user
    ptype=ptype or "read"
    if user=="Administrator": return True
    roles=_roles(user)
    if not _scope(doc,user,ptype): return False
    if roles & PRIVILEGED: return True
    if roles & READ_ONLY: return ptype in READ_TYPES | {"export"}
    if roles & ({"HR Manager"} | AGGREGATE_ROLES): return ptype in READ_TYPES
    return False


def has_plan_permission(doc,ptype="read",user=None):
    user=user or frappe.session.user
    ptype=ptype or "read"
    if user=="Administrator": return True
    roles=_roles(user)
    if not _scope(doc,user,ptype): return False
    if roles & (PRIVILEGED | {"HR Manager"}): return True
    if roles & READ_ONLY: return ptype in READ_TYPES | {"export"}
    employee=_employee(user)
    return bool(employee and employee==doc.employee and ptype in {"read","select","print"})


def has_policy_permission(doc,ptype="read",user=None):
    user=user or frappe.session.user
    ptype=ptype or "read"
    if user=="Administrator": return True
    if not _scope(doc,user,ptype): return False
    roles=_roles(user)
    return bool(roles & PRIVILEGED or ptype in READ_TYPES and roles & ({"HR Manager","Grant Manager"} | READ_ONLY))


def has_effort_permission(doc,ptype="read",user=None):
    user=user or frappe.session.user
    ptype=ptype or "read"
    if user=="Administrator": return True
    roles=_roles(user)
    if not _scope(doc,user,ptype): return False
    if roles & (PRIVILEGED | {"HR Manager"}): return True
    if roles & READ_ONLY: return ptype in READ_TYPES | {"export"}
    if "Projects Manager" in roles: return ptype in READ_TYPES
    employee=_employee(user)
    if not employee or employee!=doc.employee: return False
    if ptype in {"read","select","print"}: return True
    if ptype!="write" or doc.docstatus!=0: return False
    if doc.name and not doc.is_new():
        stored=frappe.db.get_value(doc.doctype,doc.name,["employee","docstatus"],as_dict=True)
        return bool(stored and stored.employee==employee and stored.docstatus==0)
    return True


def can_view_employee_amounts(user=None):
    return bool(_roles(user)&(PRIVILEGED|{"HR Manager","Auditor"}))


def can_view_funding_amounts(user=None):
    return bool(_roles(user)&(PRIVILEGED|{"Grant Manager","Auditor"}))


def assert_report_access(aggregate=False):
    roles=_roles()
    allowed=PRIVILEGED|READ_ONLY|{"HR Manager","Grant Manager","Projects Manager"}
    if not roles&allowed:
        frappe.throw("Not permitted to access payroll reports.",frappe.PermissionError)
    return {"employee_amounts":can_view_employee_amounts(),"funding_amounts":can_view_funding_amounts(),
            "aggregate_only":aggregate or bool(roles&AGGREGATE_ROLES and not roles&PRIVILEGED)}
