from __future__ import annotations
import json,frappe
from frappe import _
from frappe.utils import now_datetime,today,getdate,date_diff
from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled
from qorg.qorg.employee_lifecycle.separation_clearance.amounts import outstanding_by_currency

def _meta(dt):
 return frappe.get_meta(dt) if frappe.db.exists("DocType",dt) else None

def _exists(dt,filters):
 return frappe.db.exists(dt,filters) if _meta(dt) else None

def _rows(dt,employee):
 m=_meta(dt)
 if not m or not m.has_field("employee"):return []
 fs=["name","docstatus"]+[f for f in ("status","paid_amount","claimed_amount","return_amount","returned_amount") if m.has_field(f)]
 return frappe.get_all(dt,filters={"employee":employee,"docstatus":["<",2]},fields=fs,limit_page_length=0)

def _open(dt,employee):
 for r in _rows(dt,employee):
  status=r.get("status")
  if dt=="Employee Advance":
   # Paid is an outstanding receivable until claimed or returned.
   if r.docstatus==1 and status in {"Claimed","Returned","Partly Claimed and Returned","Rejected"}:
    if float(r.get("paid_amount") or 0)-float(r.get("claimed_amount") or 0)-float(r.get("return_amount") or r.get("returned_amount") or 0)<=0.000001:
     continue
  elif dt=="Expense Claim" and r.docstatus==1 and status in {"Paid","Rejected"}:
   continue
  elif dt=="Employee Benefit Claim" and r.docstatus==1:
   # Submitted benefit creates Additional Salary; payroll/final settlement owns its payment.
   continue
  return r.name
 return None

def _linked_pending(dt,employee,name,required,terminal,submitted,relieving_date=None):
 if not name:return None,bool(required)
 if not _meta(dt):return name,True
 row=frappe.get_doc(dt,name)
 if row.get("employee")!=employee or row.docstatus==2:
  return name,True
 if relieving_date and row.get("relieving_date") and getdate(row.get("relieving_date"))!=getdate(relieving_date):
  return name,True
 if dt=="Exit Interview":
  decision=row.get("employee_status") or row.get("final_decision")
  if decision=="Employee Retained" or (required and decision!="Exit Confirmed"):
   return name,True
 complete=row.get("status") in terminal and (not submitted or row.docstatus==1)
 return (None if complete else name),bool(required and not complete)

def state(employee,req_exit=True,req_ffs=True,clearance=None):
 emp=frappe.get_doc("Employee",employee);user=emp.user_id
 exit_pending,exit_missing=_linked_pending("Exit Interview",employee,clearance.get("custom_exit_interview") if clearance else None,req_exit,{"Completed","Exit Confirmed"},True,emp.get("relieving_date"))
 ffs_pending,ffs_missing=_linked_pending("Full and Final Statement",employee,clearance.get("custom_full_and_final_statement") if clearance else None,req_ffs,{"Paid"},True,emp.get("relieving_date"))
 contract=None
 if _meta("Contract") and _meta("Contract").has_field("qorg_employee"):
  contract=_exists("Contract",{"qorg_employee":employee,"qorg_contract_type":"Employment Contract","docstatus":["<",2],"qorg_lifecycle_status":["in",["Approved","Active","Pending Signature","Expiring","Suspended"]]})
 return {"advance":_open("Employee Advance",employee),"expense":_open("Expense Claim",employee),"benefit":_open("Employee Benefit Claim",employee),"salary":_exists("Salary Slip",{"employee":employee,"docstatus":0}),"ffs":ffs_pending,"ffs_missing":ffs_missing,"exit":exit_pending,"exit_missing":exit_missing,"custody":_exists("Asset Custody",{"custodian":employee,"docstatus":["<",2],"custody_status":["in",["Pending Handover","Active","Return Due","Overdue"]]}),"stock":_exists("Stock Handover",{"recipient_employee":employee,"docstatus":["<",2],"handover_status":["in",["Draft","Pending Handover","Discrepancy Review"]]}),"contract":contract,"user":user if user and frappe.db.get_value("User",user,"enabled") else None}

def _sync_dates(doc):
 if not doc.meta.has_field("custom_last_working_date"):return
 for f in ("relieving_date","last_working_date"):
  if doc.meta.has_field(f) and doc.get(f):
   doc.custom_last_working_date=doc.get(f);return
 relieving=frappe.db.get_value("Employee",doc.employee,"relieving_date")
 if relieving:doc.custom_last_working_date=relieving
def refresh(doc):
 _sync_dates(doc);s=state(doc.employee,bool(doc.get("custom_exit_interview_required")),bool(doc.get("custom_final_settlement_required")),clearance=doc)
 items=doc.get("custom_clearance_items") or [];required=[r for r in items if r.required];completed=[r for r in required if r.status in ("Completed","Exception Approved")];blocked=[r for r in required if r.status=="Blocked"]
 amounts=outstanding_by_currency(items);total=amounts["total"];pct=(len(completed)*100/len(required)) if required else 0
 values={"custom_financial_clearance_status":"Pending" if s["advance"] or s["expense"] or s["benefit"] else "Clear","custom_payroll_clearance_status":"Pending" if s["salary"] or s["ffs"] or s["ffs_missing"] else "Clear","custom_asset_clearance_status":"Pending" if s["custody"] else "Clear","custom_stock_clearance_status":"Pending" if s["stock"] else "Clear","custom_contract_clearance_status":"Pending" if s["contract"] else "Clear","custom_document_clearance_status":"Pending" if s["exit"] or s["exit_missing"] else "Clear","custom_system_access_status":"Pending Closure" if s["user"] else "Closed","custom_required_items":len(required),"custom_completed_items":len(completed),"custom_blocked_items":len(blocked),"custom_completion_percentage":pct,"custom_total_outstanding_amount":total,"custom_outstanding_currency":amounts["currency"],"custom_outstanding_by_currency":amounts["breakdown"],"custom_has_outstanding":amounts["has_outstanding"],"custom_outstanding_missing_currency":amounts["missing_currency"]}
 pending=any(v in ("Pending","Pending Closure") for v in values.values()) or len(completed)<len(required) or any(r.get("outstanding_amount") and r.get("status")!="Exception Approved" for r in items) or amounts["missing_currency"]
 values["custom_overall_clearance_status"]="Blocked" if pending else "Ready for Approval"
 for k,v in values.items():
  if doc.meta.has_field(k):doc.set(k,v)
 if doc.meta.has_field("custom_clearance_snapshot"):doc.custom_clearance_snapshot=json.dumps({"generated_on":str(now_datetime()),"state":s,"metrics":{"required":len(required),"completed":len(completed),"blocked":len(blocked),"percentage":pct,"outstanding_by_currency":amounts["by_currency"],"missing_currency":amounts["missing_currency"]}},default=str,indent=2)
 return s
def validate_employee_clearance(doc,method=None):
 if not doc.get("employee") or not company_gate_enabled(doc,"enable_extended_employee_lifecycle"):return
 _validate_clearance_items(doc)
 s=refresh(doc)
 if doc.get("custom_handover_to_employee")==doc.employee:frappe.throw(_("Handover employee cannot be the departing employee."))
 # Native boarding completion is not financial/system clearance.
 old=doc.get_doc_before_save()
 if old and not _hr_manager() and any(doc.get(f)!=old.get(f) for f in
      ("custom_exit_interview_required","custom_final_settlement_required","custom_handover_to_employee")):
  frappe.throw(_("Only HR management may change clearance requirements or handover recipient."),frappe.PermissionError)
 if old and old.get("custom_overall_clearance_status")=="Completed":
  fields=("employee","custom_exit_interview","custom_full_and_final_statement",
          "custom_exit_interview_required","custom_final_settlement_required","custom_handover_to_employee")
  current_date,previous_date=doc.get("custom_last_working_date"),old.get("custom_last_working_date")
  if any(doc.get(f)!=old.get(f) for f in fields) or (getdate(current_date) if current_date else None)!=(getdate(previous_date) if previous_date else None):
   frappe.throw(_("Reopen clearance before changing the approved scope."))
  _assert_clear(doc,s)
  doc.custom_overall_clearance_status="Completed"
  doc.custom_clearance_completed_on=old.get("custom_clearance_completed_on")
  doc.custom_clearance_completed_by=old.get("custom_clearance_completed_by")

CLEARANCE_ITEM_FIELDS=("clearance_area","required","status","responsible_role","responsible_user",
 "reference_doctype","reference_document","outstanding_amount","currency","evidence","remarks",
 "exception_approved","exception_approval_doctype","exception_approval","exception_reason","page_break")
ASSIGNEE_EDITABLE={"status","reference_doctype","reference_document","outstanding_amount","currency","evidence","remarks","page_break"}

def _hr_manager():
 return frappe.session.user=="Administrator" or bool(set(frappe.get_roles()) & {"HR Manager","System Manager"})

def _validate_clearance_items(doc):
 old=doc.get_doc_before_save()
 old_rows={r.name:r for r in (old.get("custom_clearance_items") or [])} if old else {}
 rows=doc.get("custom_clearance_items") or []
 manager=_hr_manager()
 closed=bool(old and old.get("custom_overall_clearance_status")=="Completed")
 if old and (closed or not manager) and [r.name for r in rows]!=list(old_rows):
  frappe.throw(_("Only HR management may change the checklist structure before clearance is completed."),frappe.PermissionError)
 for row in rows:
  prev=old_rows.get(row.name)
  changed={f for f in CLEARANCE_ITEM_FIELDS if row.get(f)!=(prev.get(f) if prev else None)}
  if closed and changed:
   frappe.throw(_("Reopen clearance before changing completed checklist items."))
  if prev and not manager and changed:
   if prev.get("responsible_user")!=frappe.session.user or changed-ASSIGNEE_EDITABLE:
    frappe.throw(_("Only the assigned user may update the progress and evidence of their clearance item."),frappe.PermissionError)
   if prev.get("status") in ("Completed","Exception Approved"):
    frappe.throw(_("Only HR management may reopen an approved clearance item."),frappe.PermissionError)
  if not old and not manager and row.get("status") in ("Completed","Exception Approved"):
   frappe.throw(_("A new clearance item must be reviewed before approval."),frappe.PermissionError)
  if float(row.get("outstanding_amount") or 0) and not row.get("currency"):
   frappe.throw(_("Specify the currency for every outstanding clearance amount."))
  if row.get("status") in ("Completed","Exception Approved"):
   if row.get("status")=="Exception Approved" and not (row.get("exception_approved") and row.get("exception_reason") and row.get("exception_approval")):
    frappe.throw(_("An approved clearance exception requires its reason and approval reference."))
   revised=bool(changed-{"page_break"}) or not prev
   if revised:
    if row.get("status")=="Exception Approved" and not manager:
     frappe.throw(_("Only HR Manager or System Manager may approve an exception."),frappe.PermissionError)
    if not manager and (not prev or prev.get("responsible_user")!=frappe.session.user):
     frappe.throw(_("Only the assigned user or HR management may complete the clearance item."),frappe.PermissionError)
    row.completed_by=frappe.session.user;row.completed_on=now_datetime()
   else:
    row.completed_by=prev.get("completed_by");row.completed_on=prev.get("completed_on")
  else:
   row.completed_by=None;row.completed_on=None


def _assert_clear(doc,s):
 blockers=[k for k,v in s.items() if v]
 if not doc.get("custom_last_working_date"):blockers.append("last working date")
 blockers += [r.clearance_area for r in (doc.get("custom_clearance_items") or []) if r.required and (r.status not in ("Completed","Exception Approved") or (r.status=="Exception Approved" and not (r.get("exception_approved") and r.get("exception_reason") and r.get("exception_approval"))))]
 for row in doc.get("custom_clearance_items") or []:
  if float(row.get("outstanding_amount") or 0) and (not row.get("currency") or row.get("status")!="Exception Approved" or not (row.get("exception_approved") and row.get("exception_reason") and row.get("exception_approval"))):
   blockers.append(str(row.get("clearance_area") or _("Outstanding amount")))
 if blockers:frappe.throw(_("Employee clearance cannot be completed. Outstanding: {0}").format(", ".join(blockers)))

@frappe.whitelist(methods=["POST"])
def complete_employee_clearance(doctype,name):
 doc=_clearance_doc(doctype,name)
 if frappe.session.user!="Administrator" and not set(frappe.get_roles()) & {"HR Manager","System Manager"}:
  frappe.throw(_("Only HR Manager or System Manager can close clearance."),frappe.PermissionError)
 frappe.db.get_value(doctype,name,"name",for_update=True)
 doc=_clearance_doc(doctype,name)
 if doc.docstatus!=1 or (doc.get("boarding_status") not in ("Completed","Complete") and doc.get("status") not in ("Completed","Closed")):
  frappe.throw(_("Complete the submitted native offboarding activities first."))
 already=doc.get("custom_overall_clearance_status")=="Completed"
 s=refresh(doc);_assert_clear(doc,s)
 if already:return "Completed"
 # Only derived clearance fields are written; native boarding state is untouched.
 fields=("custom_financial_clearance_status","custom_payroll_clearance_status","custom_asset_clearance_status","custom_stock_clearance_status","custom_contract_clearance_status","custom_document_clearance_status","custom_system_access_status","custom_required_items","custom_completed_items","custom_blocked_items","custom_completion_percentage","custom_total_outstanding_amount","custom_outstanding_currency","custom_outstanding_by_currency","custom_has_outstanding","custom_outstanding_missing_currency","custom_clearance_snapshot","custom_last_working_date")
 values={k:doc.get(k) for k in fields if doc.meta.has_field(k)}
 values.update(custom_overall_clearance_status="Completed",custom_clearance_completed_on=now_datetime(),custom_clearance_completed_by=frappe.session.user)
 if doc.meta.has_field("custom_reopened"):values["custom_reopened"]=0
 frappe.db.set_value(doctype,name,values)
 return "Completed"

@frappe.whitelist(methods=["POST"])
def reopen_employee_clearance(doctype,name,reason):
 if not _hr_manager():
  frappe.throw(_("Only HR Manager or System Manager can reopen clearance."),frappe.PermissionError)
 if not isinstance(reason,str) or not reason.strip():
  frappe.throw(_("A reason is required to reopen clearance."))
 _clearance_doc(doctype,name)
 frappe.db.get_value(doctype,name,"name",for_update=True)
 doc=_clearance_doc(doctype,name)
 if doc.docstatus!=1 or doc.get("custom_overall_clearance_status")!="Completed":
  frappe.throw(_("Only completed submitted clearance can be reopened."))
 frappe.db.set_value(doctype,name,{"custom_overall_clearance_status":"Reopened","custom_reopened":1,
     "custom_reopen_reason":reason.strip(),"custom_clearance_completed_by":None,"custom_clearance_completed_on":None})
 doc.add_comment("Info",_("Clearance reopened: {0}").format(frappe.utils.escape_html(reason.strip())))
 return "Reopened"

def _clearance_doc(doctype, name):
 if doctype not in ("Employee Separation", "Employee Offboarding"):
  frappe.throw(_("Unsupported employee clearance document."), frappe.PermissionError)
 doc=frappe.get_doc(doctype,name)
 doc.check_permission("write")
 if not company_gate_enabled(doc,"enable_extended_employee_lifecycle"):
  frappe.throw(_("Extended employee lifecycle is disabled for this company."))
 if doc.docstatus==2 or not doc.get("employee"):
  frappe.throw(_("An active employee clearance document is required."))
 return doc

def _access_manager():
 if frappe.session.user!="Administrator" and "System Manager" not in frappe.get_roles():
  frappe.throw(_("Only a System Manager can administer system access or bulk handover."), frappe.PermissionError)

@frappe.whitelist(methods=["POST"])
def refresh_employee_clearance(doctype,name):
 doc=_clearance_doc(doctype,name);s=refresh(doc);doc.save();return s
@frappe.whitelist(methods=["POST"])
def populate_default_clearance_items(doctype,name):
 doc=_clearance_doc(doctype,name);existing={r.clearance_area for r in doc.get("custom_clearance_items") or []}
 for area,role in [("HR and Documents","HR Manager"),("Supervisor Handover","Projects Manager"),("Finance and Advances","Accounts Manager"),("Payroll and Final Settlement","Payroll Manager"),("Assets and Custody","Asset Manager"),("Stock and Materials","Stock Manager"),("System Access","System Manager"),("Contract Closeout","HR Manager")]:
  if area not in existing:doc.append("custom_clearance_items",{"clearance_area":area,"responsible_role":role,"required":1,"status":"Pending"})
 doc.save();return len(doc.custom_clearance_items)

def _related_defaults(doctype,name,target,link_field):
 doc=_clearance_doc(doctype,name)
 existing=doc.get(link_field)
 if existing:
  linked=frappe.get_doc(target,existing);linked.check_permission("read")
  if linked.employee!=doc.employee or linked.docstatus==2:frappe.throw(_("Invalid linked clearance document."))
  return {"name":existing}
 if not frappe.has_permission(target,"create"):
  frappe.throw(_("You do not have permission to create the related document."),frappe.PermissionError)
 # Let the native form collect its own mandatory fields before saving.
 return {"defaults":{"employee":doc.employee}}

@frappe.whitelist(methods=["POST"])
def create_exit_interview(doctype,name):
 return _related_defaults(doctype,name,"Exit Interview","custom_exit_interview")

@frappe.whitelist(methods=["POST"])
def create_full_and_final_statement(doctype,name):
 return _related_defaults(doctype,name,"Full and Final Statement","custom_full_and_final_statement")
@frappe.whitelist(methods=["POST"])
def close_employee_access(doctype,name):
 doc=_clearance_doc(doctype,name)
 if doc.docstatus!=1 or doc.get("custom_overall_clearance_status")=="Completed":
  frappe.throw(_("System access closure requires a submitted, open clearance."))
 user=frappe.db.get_value("Employee",doc.employee,"user_id")
 if user in (None,"Administrator","Guest",frappe.session.user):frappe.throw(_("The linked user cannot be disabled by this action."))
 _access_manager()
 if "System Manager" in frappe.get_roles(user) and frappe.session.user!="Administrator":frappe.throw(_("Only Administrator can disable another System Manager."),frappe.PermissionError)
 frappe.db.set_value("User",user,{"enabled":0,"api_key":None,"api_secret":None});frappe.db.delete("Sessions",{"user":user});frappe.clear_cache(user=user);doc.custom_access_closed_on=now_datetime();doc.custom_system_access_status="Closed";doc.save();return user
@frappe.whitelist(methods=["POST"])
def transfer_open_responsibilities(doctype,name):
 doc=_clearance_doc(doctype,name);_access_manager()
 if doc.docstatus!=1 or doc.get("custom_overall_clearance_status")=="Completed":
  frappe.throw(_("Responsibility transfer requires a submitted, open clearance."))
 departing=frappe.get_doc("Employee",doc.employee);handover=doc.get("custom_handover_to_employee")
 if not handover:frappe.throw(_("Handover employee is required."))
 recipient=frappe.get_doc("Employee",handover)
 if recipient.company!=departing.company or recipient.status!="Active":frappe.throw(_("Handover employee must be active and in the same company."))
 source=departing.user_id;target=recipient.user_id
 if target in (None,"Administrator","Guest") or not frappe.db.get_value("User",target,"enabled"):frappe.throw(_("Handover user must be enabled."))
 if not source or not target or source==target:frappe.throw(_("Valid different source and target users are required."))
 if source in ("Administrator","Guest") or ("System Manager" in frappe.get_roles(source) and frappe.session.user!="Administrator"):
  frappe.throw(_("Only Administrator can transfer another System Manager's responsibilities."),frappe.PermissionError)
 todos=frappe.get_all("ToDo",filters={"allocated_to":source,"status":"Open"},fields=["name","reference_type","reference_name"],limit_page_length=0)
 changes=[]
 for row in todos:
  if row.reference_type and row.reference_name and not frappe.has_permission(row.reference_type,"read",doc=row.reference_name,user=target):
   frappe.throw(_("The handover user cannot read one or more assigned records. Review access before transfer."),frappe.PermissionError)
 for dt in frappe.get_all("Custom Field",filters={"fieldname":"custom_current_responsible_user"},pluck="dt",limit_page_length=0):
  if not frappe.db.exists("DocType",dt):continue
  meta=frappe.get_meta(dt)
  if meta.issingle or meta.istable or meta.is_virtual:continue
  names=frappe.get_all(dt,filters={"custom_current_responsible_user":source,"docstatus":["<",2]},pluck="name",limit_page_length=0)
  for n in names:
   linked=frappe.get_doc(dt,n)
   vals={"custom_current_responsible_user":target}
   if meta.has_field("custom_previous_responsible_user"):vals["custom_previous_responsible_user"]=source
   linked.update(vals)
   if not frappe.has_permission(dt,"read",doc=linked,user=target):
    frappe.throw(_("The handover user cannot read one or more workflow records. Review access before transfer."),frappe.PermissionError)
   changes.append((dt,n,vals))
 # No writes until all target access checks pass.
 for row in todos:frappe.db.set_value("ToDo",row.name,"allocated_to",target)
 for dt,n,vals in changes:frappe.db.set_value(dt,n,vals)
 doc.custom_responsibilities_transferred=1;doc.save();return len(todos)
