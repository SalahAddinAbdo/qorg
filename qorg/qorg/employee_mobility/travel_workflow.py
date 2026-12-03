from __future__ import annotations
import frappe

from qorg.qorg.employee_mobility.workflow_masters import ensure_workflow_masters
from frappe import _
from frappe.utils import now_datetime

SELECT_NEXT_USER_PROMPT="Select Next User"
PROMPT_TEXT="Select the next responsible user who has the required target role."
WORKFLOWS={
 "Travel Request Flow":{
  "doctype":"Travel Request",
  "states":(("Draft",0,"Employee"),("Supervisor Review",0,"HR User"),("Finance Review",0,"Accounts User"),("Security Review",0,"HR User"),("Approved",1,"HR User"),("In Progress",1,"HR User"),("Returned",1,"HR User"),("Report Pending",1,"HR User"),("Settlement Pending",1,"Accounts User"),("Closed",1,"HR Manager"),("Rejected",0,"Employee"),("Cancelled",2,"HR Manager")),
  "transitions":(("Draft","Submit","Supervisor Review","Employee",""),("Rejected","Resubmit","Supervisor Review","Employee",""),("Supervisor Review","Send Finance","Finance Review","HR User","doc.qorg_approved_total > 0"),("Supervisor Review","Approve","Approved","HR User","doc.qorg_approved_total == 0"),("Supervisor Review","Reject","Rejected","HR User",""),("Finance Review","Send Security","Security Review","Accounts User","doc.qorg_security_required == 1"),("Finance Review","Approve","Approved","Accounts User","doc.qorg_security_required == 0"),("Finance Review","Reject","Rejected","Accounts User",""),("Security Review","Approve","Approved","HR User",""),("Security Review","Reject","Rejected","HR User",""),("Approved","Start Travel","In Progress","HR User","doc.qorg_departed == 1"),("In Progress","Mark Returned","Returned","HR User","doc.qorg_returned == 1"),("Returned","Require Report","Report Pending","HR User","doc.qorg_travel_report is None"),("Returned","Require Settlement","Settlement Pending","Accounts User","doc.qorg_settlement_status != 'Settled'"),("Report Pending","Require Settlement","Settlement Pending","Accounts User","doc.qorg_travel_report is not None"),("Report Pending","Close","Closed","HR Manager","doc.qorg_travel_report is not None and doc.qorg_settlement_status == 'Settled'"),("Settlement Pending","Close","Closed","HR Manager","doc.qorg_settlement_status == 'Settled'"),("Closed","Cancel","Cancelled","HR Manager",""))},
 "Travel Report Flow":{
  "doctype":"Travel Report",
  "states":(("Draft",0,"Employee"),("Employee Submitted",0,"Employee"),("Supervisor Review",0,"HR User"),("Follow-up Pending",1,"HR User"),("Accepted",1,"HR User"),("Closed",1,"HR Manager"),("Rejected",0,"Employee"),("Cancelled",2,"HR Manager")),
  "transitions":(("Draft","Submit","Employee Submitted","Employee",""),("Employee Submitted","Send Review","Supervisor Review","Employee",""),("Supervisor Review","Require Follow-up","Follow-up Pending","HR User","doc.follow_up_status == 'Pending'"),("Supervisor Review","Accept","Accepted","HR User","doc.follow_up_status != 'Pending'"),("Supervisor Review","Reject","Rejected","HR User",""),("Rejected","Resubmit","Employee Submitted","Employee",""),("Follow-up Pending","Accept","Accepted","HR User","doc.follow_up_status == 'Completed'"),("Accepted","Close","Closed","HR Manager",""),("Closed","Cancel","Cancelled","HR Manager",""))},
}

def provision():
 states = {row[0] for spec in WORKFLOWS.values() for row in spec["states"]}
 roles = {row[2] for spec in WORKFLOWS.values() for row in spec["states"]}
 actions = {row[1] for spec in WORKFLOWS.values() for row in spec["transitions"]}
 ensure_workflow_masters(
  states=states,
  roles=roles,
  actions=actions,
  prompt_name=SELECT_NEXT_USER_PROMPT,
  prompt_text=PROMPT_TEXT,
 )
 result=[]
 for name,spec in WORKFLOWS.items():result.append(_provision_one(name,spec))
 return result

def _provision_one(name,spec):
 existing=frappe.db.exists("Workflow",name);doc=frappe.get_doc("Workflow",existing) if existing else frappe.new_doc("Workflow")
 if existing and (doc.document_type!=spec["doctype"] or doc.workflow_state_field!="workflow_state"):return {"name":name,"status":"preserved"}
 if not existing:doc.workflow_name=name;doc.document_type=spec["doctype"];doc.workflow_state_field="workflow_state"
 doc.is_active=1;doc.states=[];doc.transitions=[];state_roles={state:role for state,_status,role in spec["states"]}
 for state,status,role in spec["states"]:doc.append("states",{"state":state,"doc_status":status,"allow_edit":role})
 meta=frappe.get_meta("Workflow Transition")
 for state,action,next_state,role,condition in spec["transitions"]:
  row={"state":state,"action":action,"next_state":next_state,"allowed":role,"condition":condition,"allow_self_approval":0}
  if meta.has_field("custom_responsibility_routing"):
   final=next_state in {"Closed","Rejected","Cancelled"};row["custom_responsibility_routing"]="Clear Responsibility" if final else "Select Next User"
   if not final and meta.has_field("custom_target_role"):row["custom_target_role"]=state_roles[next_state]
   if not final and meta.has_field("custom_workflow_prompt"):row["custom_workflow_prompt"]=SELECT_NEXT_USER_PROMPT
  doc.append("transitions",row)
 doc.flags.ignore_permissions=True;doc.save();return {"name":name,"status":"updated" if existing else "created"}
def _ensure_states():
 styles={"Draft":"","Supervisor Review":"Warning","Finance Review":"Warning","Security Review":"Warning","Approved":"Success","In Progress":"Info","Returned":"Info","Report Pending":"Warning","Settlement Pending":"Warning","Closed":"Success","Employee Submitted":"Info","Follow-up Pending":"Warning","Accepted":"Success","Rejected":"Danger","Cancelled":"Danger"}
 for name,style in styles.items():
  if not frappe.db.exists("Workflow State",name):frappe.get_doc({"doctype":"Workflow State","workflow_state_name":name,"style":style}).insert(ignore_permissions=True)
def _ensure_actions():
 actions={item[1] for spec in WORKFLOWS.values() for item in spec["transitions"]}
 for name in actions:
  if not frappe.db.exists("Workflow Action Master",name):frappe.get_doc({"doctype":"Workflow Action Master","workflow_action_name":name}).insert(ignore_permissions=True)
def _ensure_prompt():
 if frappe.db.exists("DocType","Workflow Prompt") and not frappe.db.exists("Workflow Prompt",SELECT_NEXT_USER_PROMPT):frappe.get_doc({"doctype":"Workflow Prompt","prompt_name":SELECT_NEXT_USER_PROMPT,"prompt_text":PROMPT_TEXT}).insert(ignore_permissions=True)

def closure_snapshot(name):
 doc=frappe.get_doc("Travel Request",name);settings=frappe.get_single("Travel Settings");issues=[]
 reports=frappe.get_all("Travel Report",filters={"travel_request":name,"docstatus":["<",2]},fields=["name","docstatus","workflow_state","follow_up_status"])
 if settings.require_report and not any(r.docstatus==1 and r.workflow_state in ("Accepted","Closed") for r in reports):issues.append(_("An accepted Travel Report is required."))
 if settings.require_settlement and doc.qorg_settlement_status!="Settled":issues.append(_("Financial settlement must be Settled."))
 open_claims=frappe.get_all("Expense Claim",filters={"qorg_travel_request":name,"docstatus":0},pluck="name")
 if open_claims:issues.append(_("Draft Expense Claims remain: {0}.").format(", ".join(open_claims)))
 advances=frappe.get_all("Employee Advance",filters={"qorg_travel_request":name,"docstatus":1},fields=["name","status","pending_amount"])
 unsettled=[r.name for r in advances if r.status not in ("Claimed","Returned","Partly Claimed and Returned") and (r.pending_amount or 0)>0]
 if unsettled:issues.append(_("Unsettled Employee Advances remain: {0}.").format(", ".join(unsettled)))
 trips=frappe.get_all("Vehicle Trip",filters={"travel_request":name,"docstatus":1,"trip_status":["!=","Closed"]},pluck="name")
 if trips:issues.append(_("Open Vehicle Trips remain: {0}.").format(", ".join(trips)))
 if not settings.close_open_follow_up:
  pending=[r.name for r in reports if r.follow_up_status=="Pending"]
  if pending:issues.append(_("Travel follow-up remains pending."))
 return {"can_close":not issues,"issues":issues}

def close_travel(name):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("write");snapshot=closure_snapshot(name)
 if not snapshot["can_close"]:frappe.throw("<br>".join(snapshot["issues"]))
 frappe.db.set_value(doc.doctype,doc.name,{"workflow_state":"Closed","qorg_closed_on":now_datetime(),"custom_current_responsible_user":None},update_modified=True);return snapshot

def reopen_travel(name,reason):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("write");settings=frappe.get_single("Travel Settings")
 if not settings.allow_reopen:frappe.throw(_("Travel reopen is disabled in Travel Settings."))
 if doc.workflow_state!="Closed":frappe.throw(_("Only Closed travel can be reopened."))
 if not reason:frappe.throw(_("Reopen Reason is required."))
 frappe.db.set_value(doc.doctype,doc.name,{"workflow_state":"Settlement Pending","qorg_reopened_on":now_datetime(),"qorg_reopen_reason":reason,"qorg_closed_on":None},update_modified=True);return True
