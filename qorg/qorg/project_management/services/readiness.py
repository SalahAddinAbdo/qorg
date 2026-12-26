from __future__ import annotations
import frappe
from frappe.utils import cint
from qorg.qorg.project_management.settings import get_project_cycle_settings

def assess(project):
    checks=[]
    def add(key,label,passed,blocking=True,detail=""):
        checks.append({"key":key,"label":label,"passed":bool(passed),"blocking":blocking,"detail":detail})
    open_risks=frappe.db.count("Project Risk",{"project":project,"docstatus":["<",2],"status":["not in",["Closed","Inactive"]],"risk_level":["in",["High","Critical"]]})
    open_changes=frappe.db.count("Project Change Request",{"project":project,"docstatus":["<",2],"status":["not in",["Implemented","Closed","Rejected","Cancelled"]]})
    overdue=frappe.db.count("Project Compliance Deliverable",{"project":project,"docstatus":["<",2],"monitoring_status":["in",["Overdue","Critical"]]})
    settings=get_project_cycle_settings()
    beneficiary=frappe.db.exists("Project Beneficiary Plan",{"project":project,"actuals_finalized":1,"docstatus":["<",2]})
    add("risks","No open High/Critical Risks",open_risks==0,True,str(open_risks))
    add("changes","No pending Change Requests",open_changes==0,True,str(open_changes))
    add("compliance","No overdue mandatory Deliverables",overdue==0,True,str(overdue))
    add("beneficiaries","Beneficiary actuals finalized",bool(beneficiary),bool(cint(settings.require_beneficiary_finalization)))
    if settings.require_final_progress_update:
        rows = frappe.get_all("Project Progress Update", filters={"project":project,"update_type":"Final","docstatus":["<",2]},
                              fields=["status", "docstatus"] + (["workflow_state"] if frappe.get_meta("Project Progress Update").has_field("workflow_state") else []))
        final_update = any(row.get("status") == "Approved" or row.get("workflow_state") == "Approved" or row.get("docstatus") == 1 for row in rows)
        add("final_progress", "Final progress update approved", final_update)
    if settings.warn_about_open_tasks_during_closure or settings.block_closure_when_open_tasks_exist:
        open_tasks=frappe.db.count("Task",{"project":project,"status":["not in",["Completed","Cancelled"]]})
        add("tasks","No open operational Tasks",open_tasks==0,bool(settings.block_closure_when_open_tasks_exist),str(open_tasks))
    configured={row.gate_key: row for row in (settings.get("project_readiness_gates") or []) if row.get("enabled")}
    for check in checks:
        if check["key"] in configured: check["blocking"]=bool(configured[check["key"]].blocking)
    ready=not any(not c["passed"] and c["blocking"] for c in checks)
    return {"ready":ready,"checks":checks}
