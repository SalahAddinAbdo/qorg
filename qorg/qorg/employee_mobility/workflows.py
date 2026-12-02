import frappe
WORKFLOW="Time Permission"
STATES=(("Draft",0,"Employee"),("Supervisor Review",0,"HR User"),("Approved",1,"HR User"),("Reconciliation Pending",1,"HR User"),("HR Review",1,"HR User"),("Reconciled",1,"HR User"),("Action Pending",1,"HR User"),("No Action",1,"HR User"),("Closed",1,"HR User"),("Rejected",0,"Employee"),("Cancelled",2,"HR User"))
TRANSITIONS=(("Draft","Submit","Supervisor Review","Employee",1),("Rejected","Resubmit","Supervisor Review","Employee",1),("Supervisor Review","Approve","Approved","HR User",0),("Supervisor Review","Reject","Rejected","HR User",0),("Reconciled","Require Action","Action Pending","HR User",0),("Reconciled","No Action","No Action","HR User",0),("Action Pending","Close","Closed","HR User",0),("No Action","Close","Closed","HR User",0),("Closed","Cancel","Cancelled","HR User",0))
def provision():
 _ensure_actions();existing=frappe.db.exists("Workflow",WORKFLOW);doc=frappe.get_doc("Workflow",existing) if existing else frappe.new_doc("Workflow")
 if existing and not _is_managed(doc):return {"status":"preserved","name":doc.name}
 if not existing:doc.workflow_name=WORKFLOW;doc.document_type="Employee Time Permission";doc.workflow_state_field="workflow_state"
 doc.is_active=1;doc.states=[];doc.transitions=[]
 for state,status,role in STATES:doc.append("states",{"state":state,"doc_status":status,"allow_edit":role})
 for state,action,next_state,role,self_ok in TRANSITIONS:doc.append("transitions",{"state":state,"action":action,"next_state":next_state,"allowed":role,"allow_self_approval":self_ok})
 doc.send_email_alert=0;doc.flags.ignore_permissions=True;doc.save();return {"status":"updated" if existing else "created","name":doc.name}
def _ensure_actions():
 for action in ("Submit","Resubmit","Approve","Reject","Require Action","No Action","Close","Cancel"):
  if not frappe.db.exists("Workflow Action Master",action):frappe.get_doc({"doctype":"Workflow Action Master","workflow_action_name":action}).insert(ignore_permissions=True)
def _is_managed(doc):return doc.document_type=="Employee Time Permission" and doc.workflow_state_field=="workflow_state"
