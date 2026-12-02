from __future__ import annotations

import json
from pathlib import Path
import frappe
from frappe import _
from frappe.utils import now_datetime
from qorg.qorg.employee_mobility.travel_fields import TRAVEL_FIELDS
from qorg.qorg.employee_mobility.fleet_fields import FLEET_FIELDS

VERSION="2.0.7"
LEGACY_DOCTYPES=("Exit Permission","Initial Expenses Approval","Driver Evaluation")
MANAGED_FIELDS={**TRAVEL_FIELDS,**FLEET_FIELDS}


def dry_run(output_path=None):
    report={"version":VERSION,"generated_on":str(now_datetime()),"site":frappe.local.site,"legacy":[],"fields":[],"counts":counts()}
    for doctype in LEGACY_DOCTYPES:
        exists=bool(frappe.db.exists("DocType",doctype));count=frappe.db.count(doctype) if exists else 0
        report["legacy"].append({"doctype":doctype,"exists":exists,"count":count,"decision":"inventory-only; no automatic deletion"})
    for doctype,fields in MANAGED_FIELDS.items():
        for spec in fields:
            name=f"{doctype}-{spec['fieldname']}";existing=frappe.db.get_value("Custom Field",name,["fieldtype","options","module","is_system_generated"],as_dict=True)
            if not existing:status="create"
            elif _compatible(existing,spec) and existing.module=="QOrg" and existing.is_system_generated:status="managed"
            elif _compatible(existing,spec) and existing.module in (None,"") and existing.is_system_generated:status="adoptable"
            else:status="conflict"
            report["fields"].append({"name":name,"doctype":doctype,"fieldname":spec["fieldname"],"status":status,"existing":dict(existing) if existing else None,"expected":{"fieldtype":spec["fieldtype"],"options":spec.get("options") or ""}})
    report["passed"]=not any(row["status"]=="conflict" for row in report["fields"])
    if output_path:Path(output_path).write_text(json.dumps(report,indent=2,default=str),encoding="utf-8")
    return report


def reconcile(dry_run_only=True):
    report=dry_run()
    if not report["passed"]:frappe.throw(_("Employee Mobility migration has field conflicts. Run dry_run for details."))
    if dry_run_only:return report
    adopted=[]
    for row in report["fields"]:
        if row["status"]!="adoptable":continue
        frappe.db.set_value("Custom Field",row["name"],{"module":"QOrg","is_system_generated":1},update_modified=False);adopted.append(row["name"])
    report["adopted"]=adopted;report["after_counts"]=counts();return report


def counts():
    doctypes=("Employee Time Permission","Time Permission Policy","Time Permission Ledger","Travel Request","Travel Report","Employee Advance","Expense Claim","Vehicle Request","Vehicle Trip","Vehicle Inspection","Trip Feedback")
    return {doctype:(frappe.db.count(doctype) if frappe.db.exists("DocType",doctype) else None) for doctype in doctypes}


def snapshot():
    return {
        "counts":counts(),
        "workflows":frappe.get_all("Workflow",filters={"document_type":["in",["Employee Time Permission","Travel Request","Travel Report","Vehicle Request","Vehicle Trip","Vehicle Inspection","Trip Feedback"]]},pluck="name"),
        "notifications":frappe.get_all("Notification",filters={"name":["in",["Time Approval","Time Result","Time Exception","Time Action","Travel Approval","Travel Ready","Report Due","Settlement Due","Fleet Approval","Trip Overdue","Unsafe Vehicle","Low Rating"]]},pluck="name"),
        "custom_fields":frappe.get_all("Custom Field",filters={"module":"QOrg","name":["like","%qorg_%"]},pluck="name"),
        "property_setters":frappe.get_all("Property Setter",filters={"module":"QOrg"},pluck="name"),
        "email_templates":frappe.get_all("Email Template",filters={"name":["in",["Time Notice","Travel Notice","Fleet Notice"]]},pluck="name") if frappe.db.exists("DocType","Email Template") else [],
        "roles":frappe.get_all("Role",filters={"name":["in",["Fleet User","Fleet Manager"]]},pluck="name"),
        "reports":frappe.get_all("Report",filters={"module":"QOrg"},pluck="name"),
        "workflow_states":frappe.get_all("Workflow State",filters={"name":["in",["Supervisor Review","Finance Review","Security Review","Report Pending","Settlement Pending","Follow-up Pending","Accepted","HR Review","Action Pending","No Action"]]},pluck="name"),
        "workflow_actions":frappe.get_all("Workflow Action Master",pluck="name"),
        "indexes":__import__("qorg.qorg.employee_mobility.indexes",fromlist=["snapshot"]).snapshot(),
        "ledger_sources":frappe.get_all("Time Permission Ledger",filters={"docstatus":1},fields=["source_doctype","source_name","source_event"],order_by="source_doctype,source_name,source_event"),
    }


def compare(before,after):
    keys=("counts","workflows","notifications","custom_fields","property_setters","email_templates","roles","reports","workflow_states","workflow_actions","indexes","ledger_sources")
    result={}
    for key in keys:
        left=before.get(key,[]) ; right=after.get(key,[])
        result[f"{key}_equal"]=left==right if isinstance(left,dict) else sorted(left)==sorted(right)
    result["passed"]=all(result.values())
    return result


def _compatible(existing,spec):
    return existing.fieldtype==spec["fieldtype"] and (existing.options or "")== (spec.get("options") or "")
