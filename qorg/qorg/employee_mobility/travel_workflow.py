from __future__ import annotations
import frappe

from qorg.qorg.employee_mobility.workflow_masters import ensure_workflow_masters
from frappe import _
from frappe.utils import now_datetime
from . import travel_state

SELECT_NEXT_USER_PROMPT="Select Next User"
PROMPT_TEXT="Select the next responsible user who has the required target role."
WORKFLOWS={
 "Travel Request Flow":{
  "doctype":"Travel Request",
  "states":(("Draft",0,"Employee"),("Supervisor Review",0,"HR User"),("Finance Review",0,"Accounts User"),("Security Review",0,"HR User"),("Approved",1,"HR User"),("In Progress",1,"HR User"),("Returned",1,"HR User"),("Report Pending",1,"HR User"),("Settlement Pending",1,"Accounts User"),("Closed",1,"HR Manager"),("Rejected",0,"Employee"),("Cancelled",2,"HR Manager")),
  "transitions":(("Draft","Submit","Supervisor Review","Employee",""),("Rejected","Resubmit","Supervisor Review","Employee",""),("Supervisor Review","Send Finance","Finance Review","HR User","doc.qorg_approved_total > 0"),("Supervisor Review","Approve","Approved","HR User","doc.qorg_approved_total == 0"),("Supervisor Review","Reject","Rejected","HR User",""),("Finance Review","Send Security","Security Review","Accounts User","doc.qorg_security_required == 1"),("Finance Review","Approve","Approved","Accounts User","doc.qorg_security_required == 0"),("Finance Review","Reject","Rejected","Accounts User",""),("Security Review","Approve","Approved","HR User",""),("Security Review","Reject","Rejected","HR User",""),("Approved","Start Travel","In Progress","HR User","doc.qorg_departed == 1"),("In Progress","Mark Returned","Returned","HR User","doc.qorg_returned == 1"),("Returned","Close","Closed","HR Manager","doc.qorg_returned == 1"),("Returned","Require Report","Report Pending","HR User","doc.qorg_travel_report is None"),("Returned","Require Settlement","Settlement Pending","Accounts User","doc.qorg_settlement_status != 'Settled'"),("Report Pending","Require Settlement","Settlement Pending","Accounts User","doc.qorg_travel_report is not None"),("Report Pending","Close","Closed","HR Manager","doc.qorg_travel_report is not None and doc.qorg_settlement_status == 'Settled'"),("Settlement Pending","Close","Closed","HR Manager","doc.qorg_settlement_status == 'Settled'"),("Closed","Reopen","Settlement Pending","HR Manager",""),("Closed","Cancel","Cancelled","HR Manager",""))},
 "Travel Report Flow":{
  "doctype":"Travel Report",
  "states":(("Draft",0,"Employee"),("Employee Submitted",0,"Employee"),("Supervisor Review",0,"HR User"),("Follow-up Pending",1,"HR User"),("Accepted",1,"HR User"),("Closed",1,"HR Manager"),("Rejected",0,"Employee"),("Cancelled",2,"HR Manager")),
  "transitions":(("Draft","Submit","Employee Submitted","Employee",""),("Employee Submitted","Send Review","Supervisor Review","Employee",""),("Supervisor Review","Require Follow-up","Follow-up Pending","HR User","doc.follow_up_status == 'Pending'"),("Supervisor Review","Accept","Accepted","HR User","doc.follow_up_status != 'Pending'"),("Supervisor Review","Reject","Rejected","HR User",""),("Rejected","Resubmit","Employee Submitted","Employee",""),("Follow-up Pending","Accept","Accepted","HR User","doc.follow_up_status == 'Completed'"),("Accepted","Close","Closed","HR Manager",""),("Closed","Cancel","Cancelled","HR Manager",""))},
}

INTAKE_TRANSITIONS = {
 "Travel Request Flow": {("Draft","Submit","Supervisor Review"),("Rejected","Resubmit","Supervisor Review")},
 "Travel Report Flow": {("Draft","Submit","Employee Submitted"),("Rejected","Resubmit","Employee Submitted"),("Employee Submitted","Send Review","Supervisor Review")},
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
 if existing:return {"name":name,"status":"preserved"}
 if not existing:doc.workflow_name=name;doc.document_type=spec["doctype"];doc.workflow_state_field="workflow_state"
 doc.is_active=0;doc.states=[];doc.transitions=[];state_roles={state:role for state,_status,role in spec["states"]}
 for state,status,role in spec["states"]:doc.append("states",{"state":state,"doc_status":status,"allow_edit":role})
 meta=frappe.get_meta("Workflow Transition")
 for state,action,next_state,role,condition in spec["transitions"]:
  row={"state":state,"action":action,"next_state":next_state,"allowed":role,"condition":condition,"allow_self_approval":int((state,action,next_state) in INTAKE_TRANSITIONS.get(name,set()))}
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
 from .travel_finance import settlement_values
 doc=frappe.get_doc("Travel Request",name);settings=frappe.get_single("Travel Settings");issues=[]
 if doc.docstatus!=1 or not doc.qorg_returned:issues.append(_("The travel must be submitted and returned."))
 financials=settlement_values(doc)
 reports=frappe.get_all("Travel Report",filters={"travel_request":name,"docstatus":["<",2]},fields=["name","docstatus","workflow_state","follow_up_status"])
 if settings.require_report and not any(r.docstatus==1 for r in reports):issues.append(_("A submitted Travel Report is required."))
 if settings.require_settlement and financials["qorg_settlement_status"]!="Settled":issues.append(_("Financial settlement must be Settled."))
 open_claims=frappe.get_all("Expense Claim",filters={"qorg_travel_request":name,"docstatus":0},pluck="name")
 if open_claims:issues.append(_("Draft Expense Claims remain: {0}.").format(", ".join(open_claims)))
 open_advances=frappe.get_all("Employee Advance",filters={"qorg_travel_request":name,"docstatus":0},pluck="name")
 if open_advances:issues.append(_("Draft Employee Advances remain: {0}.").format(", ".join(open_advances)))
 if any(r.get("employee_settlement_relevant") and r.get("settlement_method")=="Direct Payment" for r in (doc.get("qorg_funding") or [])):
  issues.append(_("Direct payments marked employee-settlement relevant require verified native accounting settlement before closure; planned funding alone is not proof."))
 if financials["qorg_recoverable_total"]>0.005 or financials["qorg_payable_total"]>0.005:
  issues.append(_("Unsettled employee travel balances remain."))
 trips=frappe.get_all("Vehicle Trip",filters={"travel_request":name,"docstatus":["<",2],"trip_status":["!=","Closed"]},pluck="name")
 if trips:issues.append(_("Open Vehicle Trips remain: {0}.").format(", ".join(trips)))
 if not settings.close_open_follow_up:
  pending=[r.name for r in reports if r.follow_up_status=="Pending"]
  if pending:issues.append(_("Travel follow-up remains pending."))
 return {"can_close":not issues,"issues":issues,"financials":financials}

def close_travel(name):
 from .travel_finance import _request
 doc=_request(name,"write",lock=True);_require_hr_manager()
 from qorg.qorg.workflow.provisioning import has_active_workflow
 if has_active_workflow(doc.doctype):frappe.throw(_("Use the active workflow to close travel."))
 if not travel_state.can_claim(doc):frappe.throw(_("Travel must be submitted, returned and open."))
 snapshot=closure_snapshot(name)
 if not snapshot["can_close"]:frappe.throw("<br>".join(snapshot["issues"]))
 frappe.db.set_value(doc.doctype,doc.name,{**snapshot["financials"],"qorg_closed_on":now_datetime(),"custom_current_responsible_user":None},update_modified=True);return snapshot

def reopen_travel(name,reason):
 from .travel_finance import _request
 doc=_request(name,"write",lock=True);_require_hr_manager();settings=frappe.get_single("Travel Settings")
 if not settings.allow_reopen:frappe.throw(_("Travel reopen is disabled in Travel Settings."))
 from qorg.qorg.workflow.provisioning import has_active_workflow
 if has_active_workflow(doc.doctype):frappe.throw(_("Configure and use an authorized workflow reopen transition, or use native travel without a workflow."))
 if doc.docstatus!=1 or not travel_state.is_closed(doc):frappe.throw(_("Only submitted closed travel can be reopened."))
 if not (reason or "").strip():frappe.throw(_("Reopen Reason is required."))
 frappe.db.set_value(doc.doctype,doc.name,{"qorg_reopened_on":now_datetime(),"qorg_reopen_reason":reason,"qorg_closed_on":None},update_modified=True);return True


def _require_hr_manager():
 if frappe.session.user!="Administrator" and "HR Manager" not in frappe.get_roles():
  frappe.throw(_("Only HR Manager may close or reopen travel."),frappe.PermissionError)

def validate_workflow_closure(doc,method=None):
 if not doc.meta.has_field("qorg_returned"):return
 from .settings import travel_settings
 if not travel_settings(doc.company)["enabled"]:return
 frappe.db.get_value("Travel Request",doc.name,"name",for_update=True)
 old=doc.get_doc_before_save()
 from qorg.qorg.workflow.provisioning import has_active_workflow
 if old:
  protected=("qorg_departed","qorg_actual_departure","qorg_returned","qorg_actual_return","qorg_closed_on","qorg_reopened_on","qorg_reopen_reason","qorg_vehicle_request","qorg_travel_report","qorg_missing_report_reminder_on")
  if any(doc.get(field)!=old.get(field) for field in protected):
   frappe.throw(_("Use the controlled travel actions to change operational evidence or links."))
 active=has_active_workflow(doc.doctype)
 if not active or doc.get("workflow_state")!="Closed" or (old and old.get("workflow_state")=="Closed"):
  if active and old and old.get("workflow_state")=="Closed" and doc.get("workflow_state")!="Closed":
   _require_hr_manager()
   if not frappe.db.get_single_value("Travel Settings","allow_reopen"):
    frappe.throw(_("Travel reopen is disabled."))
   doc.qorg_closed_on=None
   doc.qorg_reopened_on=now_datetime()
   doc.qorg_reopen_reason=_("Reopened through authorized workflow transition.")

  # Derived amounts may be refreshed, but not edited to fabricate a settlement.
  fields=("qorg_advance_paid","qorg_claimed_total","qorg_payable_total","qorg_recoverable_total","qorg_settlement_status")
  if old and any(doc.get(f)!=old.get(f) for f in fields):
   from .travel_finance import settlement_values
   for field,value in settlement_values(doc).items():doc.set(field,value)
  return
 _require_hr_manager()
 snapshot=closure_snapshot(doc.name)
 if not snapshot["can_close"]:frappe.throw("<br>".join(snapshot["issues"]))
 for field,value in snapshot["financials"].items():doc.set(field,value)
 doc.qorg_closed_on=now_datetime()

def before_cancel_travel(doc,method=None):
 frappe.db.get_value("Travel Request",doc.name,"name",for_update=True)
 for dt,field in (("Employee Advance","qorg_travel_request"),("Expense Claim","qorg_travel_request"),("Travel Report","travel_request"),("Vehicle Request","travel_request"),("Vehicle Trip","travel_request")):
  if frappe.db.exists("DocType",dt) and frappe.get_meta(dt).has_field(field) and frappe.db.exists(dt,{field:doc.name,"docstatus":["<",2]}):
   frappe.throw(_("Cancel or remove linked {0} documents before cancelling travel.").format(dt))


def linked_travel_names(doc):
    if doc.doctype in ("Expense Claim","Employee Advance"):
        return {doc.qorg_travel_request} if doc.get("qorg_travel_request") else set()
    references=set()
    for row in doc.get("accounts" if doc.doctype=="Journal Entry" else "references") or []:
        dt=row.get("reference_type") or row.get("reference_doctype")
        if dt in ("Expense Claim","Employee Advance") and row.get("reference_name"):
            references.add((dt,row.reference_name))
    names=set()
    for dt,name in references:
        if frappe.get_meta(dt).has_field("qorg_travel_request"):
            travel=frappe.db.get_value(dt,name,"qorg_travel_request")
            if travel:
                names.add(travel)
    return names


def guard_closed_travel_payment(doc,method=None):
 travel_names=linked_travel_names(doc)
 for travel in sorted(travel_names):
  state=frappe.db.get_value("Travel Request",travel,["workflow_state","qorg_closed_on","qorg_reopened_on"],as_dict=True,for_update=True)
  if state and travel_state.is_closed(state):frappe.throw(_("Reopen linked travel {0} before changing payment.").format(travel))
 if method == "before_submit" and doc.doctype == "Payment Entry" and doc.get("payment_type") == "Pay" and travel_names:
  # Recheck linked employee obligations under the same travel lock. Draft
  # payments may have been created before another payment consumed the balance.
  from frappe.utils import flt
  from .travel_finance import payment_capacity, validate_payment_amount
  amounts = {}
  for row in doc.get("references") or []:
   dt, name = row.get("reference_doctype"), row.get("reference_name")
   if dt not in ("Expense Claim", "Employee Advance") or not name:
    continue
   travel = frappe.db.get_value(dt, name, "qorg_travel_request")
   if travel not in travel_names:
    continue
   key = (dt, name)
   amount = flt(row.allocated_amount)
   if amount <= 0:
    continue  # returns and other native non-disbursement paths are not changed
   amounts[key] = amounts.get(key, 0) + amount
  for (dt, name), amount in sorted(amounts.items()):
   frappe.db.get_value(dt, name, "name", for_update=True)
   source = frappe.get_doc(dt, name)
   if source.docstatus != 1 or source.company != doc.company or source.employee != doc.party:
    frappe.throw(_("Payment source must be a submitted document for this employee and travel."))
   total, outstanding = payment_capacity(source)
   validate_payment_amount(amount, outstanding, frappe.get_precision("Payment Entry Reference", "allocated_amount"))


def guard_closed_travel_source(doc, method=None):
    # Native claims and advances cannot change closure evidence in either direction.
    travel = doc.get("qorg_travel_request") or (doc.get("travel_request") if doc.doctype == "Travel Report" else None)
    if not travel:
        return
    state = frappe.db.get_value("Travel Request", travel,
        ["workflow_state", "qorg_closed_on", "qorg_reopened_on"], as_dict=True, for_update=True)
    if state and travel_state.is_closed(state):
        frappe.throw(_("Reopen linked travel {0} before changing {1}.").format(travel, doc.doctype))
