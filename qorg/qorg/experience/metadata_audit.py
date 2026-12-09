"""Read-only metadata, field dependency, link target, and filter audit."""
from __future__ import annotations
import re
import frappe

IGNORED_FIELDS={"docstatus","name","owner","creation","modified","modified_by","idx","workflow_state"}

def _field_issues(doctype):
    meta=frappe.get_meta(doctype); names={f.fieldname for f in meta.fields if f.fieldname}; issues=[]
    for f in meta.fields:
        if f.fieldtype in ("Link","Dynamic Link","Table","Table MultiSelect") and not f.options:
            issues.append({"doctype":doctype,"field":f.fieldname,"code":"missing_options"})
        if f.fieldtype=="Dynamic Link" and f.options not in names:
            issues.append({"doctype":doctype,"field":f.fieldname,"code":"dynamic_link_controller_missing","target":f.options})
        if f.fieldtype=="Select" and not f.options:
            issues.append({"doctype":doctype,"field":f.fieldname,"code":"select_missing_options"})
        if f.reqd and f.hidden and not (f.read_only or getattr(f,"is_system_generated",0)):
            issues.append({"doctype":doctype,"field":f.fieldname,"code":"required_hidden_user_field"})
        for prop in ("depends_on","mandatory_depends_on","read_only_depends_on"):
            value=getattr(f,prop,None)
            if isinstance(value,str):
                for ref in re.findall(r"doc\.([A-Za-z_][A-Za-z0-9_]*)",value):
                    if ref not in names and ref not in IGNORED_FIELDS:
                        issues.append({"doctype":doctype,"field":f.fieldname,"code":"unknown_dependency","property":prop,"target":ref})
    return issues

@frappe.whitelist()
def run():
    frappe.only_for("System Manager")
    doctypes=frappe.get_all("DocType",filters={"module":"QOrg","custom":0},pluck="name",order_by="name")
    issues=[]
    for doctype in doctypes:
        issues.extend(_field_issues(doctype))
    missing_targets=[]
    for doctype in doctypes:
        for field in frappe.get_meta(doctype).fields:
            if field.fieldtype in ("Link","Table","Table MultiSelect") and field.options and not frappe.db.exists("DocType",field.options):
                missing_targets.append({"doctype":doctype,"field":field.fieldname,"target":field.options})
    return {"doctype_count":len(doctypes),"issues":issues,"missing_link_targets":missing_targets,"ok":not issues and not missing_targets}
