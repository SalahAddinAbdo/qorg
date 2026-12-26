import frappe

from qorg.qorg.employee_mobility.workflow_masters import ensure_workflow_masters
WORKFLOWS={
 "Vehicle Request Flow":{"doctype":"Vehicle Request","states":(("Draft",0,"Employee"),("Supervisor Approval",0,"HR User"),("Fleet Assignment",0,"Fleet User"),("Assigned",1,"Fleet User"),("Trip Created",1,"Fleet User"),("Completed",1,"Fleet Manager"),("Rejected",0,"Employee"),("Cancelled",2,"Fleet Manager")),"transitions":(("Draft","Submit","Supervisor Approval","Employee"),("Supervisor Approval","Approve","Fleet Assignment","HR User"),("Supervisor Approval","Reject","Rejected","HR User"),("Rejected","Resubmit","Supervisor Approval","Employee"),("Fleet Assignment","Assign","Assigned","Fleet User"),("Assigned","Create Trip","Trip Created","Fleet User"),("Trip Created","Complete","Completed","Fleet Manager"),("Completed","Cancel","Cancelled","Fleet Manager"))},
 "Vehicle Trip Flow":{"doctype":"Vehicle Trip","states":(("Prepared",0,"Fleet User"),("Pre-trip Check",0,"Fleet User"),("Ready",1,"Fleet User"),("In Progress",1,"Fleet User"),("Returned",1,"Fleet User"),("Post-trip Check",1,"Fleet User"),("Closed",1,"Fleet Manager"),("Cancelled",2,"Fleet Manager")),"transitions":(("Prepared","Inspect","Pre-trip Check","Fleet User"),("Pre-trip Check","Approve","Ready","Fleet User"),("Ready","Start","In Progress","Fleet User"),("In Progress","Return","Returned","Fleet User"),("Returned","Inspect","Post-trip Check","Fleet User"),("Post-trip Check","Close","Closed","Fleet Manager"),("Closed","Cancel","Cancelled","Fleet Manager"))},
 "Vehicle Inspection Flow":{"doctype":"Vehicle Inspection","states":(("Draft",0,"Fleet User"),("Completed",1,"Fleet User"),("Passed",1,"Fleet User"),("Action Required",1,"Fleet Manager"),("Closed",1,"Fleet Manager"),("Cancelled",2,"Fleet Manager")),"transitions":(("Draft","Complete","Completed","Fleet User"),("Completed","Pass","Passed","Fleet User"),("Completed","Require Action","Action Required","Fleet User"),("Passed","Close","Closed","Fleet Manager"),("Action Required","Close","Closed","Fleet Manager"),("Closed","Cancel","Cancelled","Fleet Manager"))},
 "Trip Feedback Flow":{"doctype":"Trip Feedback","states":(("Draft",0,"Employee"),("Submitted",1,"Employee"),("Reviewed",1,"Fleet Manager"),("Closed",1,"Fleet Manager"),("Cancelled",2,"Fleet Manager")),"transitions":(("Draft","Submit","Submitted","Employee"),("Submitted","Review","Reviewed","Fleet Manager"),("Submitted","Close","Closed","Fleet Manager"),("Reviewed","Close","Closed","Fleet Manager"),("Closed","Cancel","Cancelled","Fleet Manager"))},
}
def provision():
 states = {row[0] for spec in WORKFLOWS.values() for row in spec["states"]}
 roles = {row[2] for spec in WORKFLOWS.values() for row in spec["states"]}
 actions = {row[1] for spec in WORKFLOWS.values() for row in spec["transitions"]}
 ensure_workflow_masters(
  states=states,
  roles=roles,
  actions=actions,
  prompt_name="Select Next User",
  prompt_text="Select the user who will be responsible for the next workflow state.",
 )
 result=[]
 for name,spec in WORKFLOWS.items():
  existing=frappe.db.exists("Workflow",name);doc=frappe.get_doc("Workflow",existing) if existing else frappe.new_doc("Workflow")
  if existing and (doc.document_type!=spec["doctype"] or doc.workflow_state_field!="workflow_state"):result.append({"name":name,"status":"preserved"});continue
  if not existing:doc.workflow_name=name;doc.document_type=spec["doctype"];doc.workflow_state_field="workflow_state"
  doc.is_active=1;doc.states=[];doc.transitions=[];roles={state:role for state,_status,role in spec["states"]}
  for state,status,role in spec["states"]:doc.append("states",{"state":state,"doc_status":status,"allow_edit":role})
  meta=frappe.get_meta("Workflow Transition")
  for state,action,next_state,role in spec["transitions"]:
   row={"state":state,"action":action,"next_state":next_state,"allowed":role,"allow_self_approval":int(state in ("Draft","Rejected") and action in ("Submit","Resubmit"))}
   if meta.has_field("custom_responsibility_routing"):
    final=next_state in ("Closed","Completed","Rejected","Cancelled");row["custom_responsibility_routing"]="Clear Responsibility" if final else "Select Next User"
    if not final and meta.has_field("custom_target_role"):row["custom_target_role"]=roles[next_state]
    if not final and meta.has_field("custom_workflow_prompt"):row["custom_workflow_prompt"]="Select Next User"
   doc.append("transitions",row)
  doc.flags.ignore_permissions=True;doc.save();result.append({"name":name,"status":"updated" if existing else "created"})
 return result
def _ensure_roles():
 for name in ("Fleet User","Fleet Manager"):
  if not frappe.db.exists("Role",name):frappe.get_doc({"doctype":"Role","role_name":name,"desk_access":1}).insert(ignore_permissions=True)
def _ensure_actions():
 for name in {x[1] for spec in WORKFLOWS.values() for x in spec["transitions"]}:
  if not frappe.db.exists("Workflow Action Master",name):frappe.get_doc({"doctype":"Workflow Action Master","workflow_action_name":name}).insert(ignore_permissions=True)
