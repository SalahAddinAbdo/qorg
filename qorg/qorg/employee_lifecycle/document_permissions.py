import frappe
SELF_VISIBLE = {"Normal", "Internal", "Confidential"}
PRIVILEGED={"System Manager","HR Manager"}

def query_condition(user=None):
    user=user or frappe.session.user
    roles=set(frappe.get_roles(user))
    if user=="Administrator" or roles.intersection(PRIVILEGED): return ""
    if user == "Guest": return "1=0"
    employee=frappe.db.get_value("Employee",{"user_id":user},"name")
    if employee:
        levels = ",".join(frappe.db.escape(level) for level in sorted(SELF_VISIBLE))
        return f"(`tabEmployee Document Record`.`subject_doctype`='Employee' and `tabEmployee Document Record`.`subject_name`={frappe.db.escape(employee)} and `tabEmployee Document Record`.`confidentiality_level` in ({levels}))"
    return "1=0"

def has_permission(doc,user=None,permission_type=None, ptype=None):
    permission_type = ptype or permission_type
    user=user or frappe.session.user
    roles=set(frappe.get_roles(user))
    if user=="Administrator" or roles.intersection(PRIVILEGED): return True
    if user == "Guest": return False
    if doc.name and not doc.is_new():
        doc = frappe.get_doc(doc.doctype, doc.name)
    employee=frappe.db.get_value("Employee",{"user_id":user},"name")
    if employee and doc.subject_doctype=="Employee" and doc.subject_name==employee and doc.confidentiality_level in SELF_VISIBLE:
        return permission_type in (None,"read","select","print")
    return False
