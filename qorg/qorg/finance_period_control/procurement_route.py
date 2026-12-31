import frappe
from frappe import _
from frappe.utils import now_datetime
from qorg.qorg.procurement_contracting.material_request import (
    apply_procurement_policy,
    is_extended_procurement_enabled,
)
EXCEPTION_MODES={"Direct","Single Source","Emergency"}

def _method(name):return (frappe.db.get_value("Procurement Method",name,["procurement_mode","requires_procurement_process","allows_direct_purchase_order"],as_dict=True) or frappe._dict()) if name else frappe._dict()
def _mr_names(doc):return sorted({r.get("material_request") or frappe.db.get_value("Material Request Item",r.get("material_request_item"),"parent") for r in doc.items if r.get("material_request") or r.get("material_request_item")}-{None,""})
def _po_names(doc):return sorted({r.get("purchase_order") or frappe.db.get_value("Purchase Order Item",r.get("po_detail"),"parent") for r in doc.items if r.get("purchase_order") or r.get("po_detail")}-{None,""})
def _all_linked(doc,kind):
 flags=[bool(r.get("material_request") or r.get("material_request_item")) if kind=="PO" else bool(r.get("purchase_order") or r.get("po_detail")) for r in doc.items]
 if any(flags) and not all(flags):frappe.throw(_("Linked and standalone rows cannot be combined in one {0}.").format(doc.doctype))
 return bool(flags and all(flags))
def _apply(doc,values):
 for k,v in values.items():doc.set(k,v)
def _approval_payload(doc):
 fields=("company","currency","supplier","project","custom_project","custom_budget_line",
         "material_request_type","custom_procurement_type","custom_procurement_risk_level",
         "custom_procurement_policy_rule","custom_procurement_method","qorg_procurement_method",
         "qorg_route_reason","qorg_route_approval_reference")
 rows=("item_code","qty","rate","amount","project","custom_project","budget_line","custom_budget_line",
       "custom_estimated_unit_cost","custom_estimated_amount","custom_estimate_currency",
       "custom_estimate_exchange_rate","custom_estimated_base_amount","custom_estimate_base_currency")
 return ([doc.get(key) for key in fields], [[row.get(key) for key in rows] for row in (doc.get("items") or [])])

def _preserve_local_approval(doc):
 old=doc.get_doc_before_save()
 if old and old.get("qorg_route_approval_status") in ("Approved","Rejected") and old.get("qorg_route_approved_by") and old.get("qorg_route_approved_on") and _approval_payload(old)==_approval_payload(doc):
  _apply(doc,{key:old.get(key) for key in ("qorg_route_approval_status","qorg_route_approved_by","qorg_route_approved_on")})
 else:
  _apply(doc,{"qorg_route_approval_status":"Pending","qorg_route_approved_by":None,"qorg_route_approved_on":None})

def validate_material_request(doc, method=None):
 if doc.material_request_type != "Purchase":
  return
 if not is_extended_procurement_enabled(doc):
  return
 method_name = doc.get("custom_procurement_method")
 if not method_name:
  apply_procurement_policy(doc)
  method_name = doc.get("custom_procurement_method")
 if not method_name:
  frappe.throw(_("The Procurement Method could not be resolved from the active Procurement Policy Rules."))
 spec=_method(method_name);exception=spec.procurement_mode in EXCEPTION_MODES
 if exception:
  if not doc.qorg_route_reason:frappe.throw(_("Exception Reason is required for this procurement method."))
  if not doc.qorg_route_approval_reference:frappe.throw(_("Approval Reference is required for this procurement method."))
  _preserve_local_approval(doc)
  if doc.docstatus==1 and doc.qorg_route_approval_status!="Approved":frappe.throw(_("Approve the exception procurement route before submitting the Material Request."))
 else:_apply(doc,{"qorg_route_approval_status":"Not Required","qorg_route_approved_by":None,"qorg_route_approved_on":None})
def validate_purchase_order(doc,method=None):
 if not is_extended_procurement_enabled(doc):return
 linked=_all_linked(doc,"PO")
 if doc.get("custom_framework_call_off"):
  from qorg.qorg.procurement_contracting.framework_order import validate_order
  call_off,agreement=validate_order(doc)
  methods={frappe.db.get_value("Material Request",x,"custom_procurement_method") for x in _mr_names(doc)} if linked else {doc.get("qorg_procurement_method")}
  if len(methods)!=1:frappe.throw(_("All Material Requests must use the same Framework procurement method."))
  method_name=methods.pop()
  spec=_method(method_name)
  if not method_name or spec.procurement_mode!="Framework" or frappe.db.get_value("Procurement Method",method_name,"docstatus")!=1 or frappe.db.get_value("Procurement Method",method_name,"disabled"):
   frappe.throw(_("Select an active submitted Framework Procurement Method for this Call Off."))
  if not linked and any(not (r.get("project") or doc.get("project")) or not r.get("budget_line") for r in doc.items):
   frappe.throw(_("Project and Budget Line are required for standalone Purchase Order rows."))
  _apply(doc,{"qorg_procurement_method":method_name,"qorg_route_source":"Framework Call Off","qorg_route_inherited":int(linked),"qorg_procurement_process":agreement.procurement_process,"qorg_award_decision":None,"qorg_route_approval_status":"Not Required","qorg_route_reason":None,"qorg_route_approval_reference":None,"qorg_route_approved_by":None,"qorg_route_approved_on":None})
  return
 if linked:
  mrs=_mr_names(doc)
  if not mrs:frappe.throw(_("Linked Material Request could not be resolved."))
  methods={frappe.db.get_value("Material Request",x,"custom_procurement_method") for x in mrs}
  if len(methods)!=1:frappe.throw(_("All Material Requests in a Purchase Order must use the same Procurement Method."))
  method_name=methods.pop();spec=_method(method_name)
  if spec.procurement_mode=="Framework":frappe.throw(_("Select the approved Framework Call Off before saving this Purchase Order."))
  processes=frappe.get_all("Procurement Process",filters={"material_request":["in",mrs],"docstatus":["<",2]},fields=["name","status","procurement_method","company","currency"])
  if len(processes)>1:frappe.throw(_("The Purchase Order cannot combine more than one Procurement Process."))
  process=frappe._dict(processes[0]) if processes else frappe._dict()
  if process and (doc.company!=process.company or doc.currency!=process.currency):frappe.throw(_("Purchase Order company and currency must match the procurement process."))
  if process and process.procurement_method and process.procurement_method!=method_name:frappe.throw(_("Procurement Process method does not match the Material Request method."))
  mr_statuses={frappe.db.get_value("Material Request",x,"qorg_route_approval_status") for x in mrs}
  if spec.procurement_mode in EXCEPTION_MODES:
   if mr_statuses!={"Approved"}:frappe.throw(_("The exception procurement route must be approved on the Material Request before creating the Purchase Order."))
  if spec.requires_procurement_process:
   if not process or process.status not in ("Award Approved","Closed"):frappe.throw(_("The Procurement Process must reach Award Approved before the Purchase Order can be submitted."))
  award=None
  if process and process.status in ("Award Approved","Closed"):
   from qorg.qorg.procurement_contracting.stage_controls import approved_award
   awarded=approved_award(process.name)
   if doc.supplier!=awarded.awarded_supplier:frappe.throw(_("Purchase Order supplier must match the approved award."))
   award=awarded.name
  mr=frappe.get_doc("Material Request",mrs[0]);_apply(doc,{"qorg_procurement_method":method_name,"qorg_route_source":"Award Decision" if award else ("Procurement Process" if process else "Material Request"),"qorg_route_inherited":1,"qorg_procurement_process":process.name if process else None,"qorg_award_decision":award,"qorg_route_approval_status":"Approved" if process else mr.qorg_route_approval_status,"qorg_route_reason":mr.qorg_route_reason,"qorg_route_approval_reference":mr.qorg_route_approval_reference,"qorg_route_approved_by":mr.qorg_route_approved_by,"qorg_route_approved_on":mr.qorg_route_approved_on})
 else:
  method_name=doc.qorg_procurement_method;spec=_method(method_name)
  if not method_name or spec.procurement_mode not in EXCEPTION_MODES or not spec.allows_direct_purchase_order:frappe.throw(_("Standalone Purchase Orders require an approved Direct, Single Source, or Emergency Procurement Method that allows direct Purchase Orders."))
  _apply(doc,{"qorg_procurement_method":method_name,"qorg_route_source":"Standalone Document","qorg_route_inherited":0,"qorg_route_approval_status":doc.qorg_route_approval_status or "Pending","qorg_route_reason":doc.qorg_route_reason,"qorg_route_approval_reference":doc.qorg_route_approval_reference})
  _preserve_local_approval(doc)
  missing=[str(r.idx) for r in doc.items if not (r.get("project") or doc.get("project")) or not r.get("budget_line")]
  if missing:frappe.throw(_("Project and Budget Line are required for standalone Purchase Order rows: {0}").format(", ".join(missing)))
  if not doc.qorg_route_reason or not doc.qorg_route_approval_reference:frappe.throw(_("Standalone Purchase Orders require an Exception Reason and Approval Reference."))
  if doc.docstatus==1 and doc.qorg_route_approval_status!="Approved":frappe.throw(_("Standalone Purchase Order route must be approved before submission."))
def validate_purchase_invoice(doc,method=None):
 if doc.get("is_return") or not is_extended_procurement_enabled(doc):return
 linked=_all_linked(doc,"PI")
 if linked:
  pos=_po_names(doc)
  if not pos:frappe.throw(_("Linked Purchase Order could not be resolved."))
  routes=[frappe.db.get_value("Purchase Order",x,["qorg_procurement_method","qorg_procurement_process","qorg_award_decision","qorg_route_approval_status","qorg_route_reason","qorg_route_approval_reference","qorg_route_approved_by","qorg_route_approved_on"],as_dict=True) for x in pos]
  if len({x.qorg_procurement_method for x in routes})!=1:frappe.throw(_("All Purchase Orders in a Purchase Invoice must use the same Procurement Method."))
  if len({(x.qorg_procurement_process or "",x.qorg_award_decision or "") for x in routes})!=1:frappe.throw(_("Purchase Orders from different procurement processes or awards cannot share one Purchase Invoice."))
  x=routes[0];_apply(doc,{"qorg_procurement_method":x.qorg_procurement_method,"qorg_route_source":"Purchase Order","qorg_route_inherited":1,"qorg_procurement_process":x.qorg_procurement_process,"qorg_award_decision":x.qorg_award_decision,"qorg_route_approval_status":x.qorg_route_approval_status,"qorg_route_reason":x.qorg_route_reason,"qorg_route_approval_reference":x.qorg_route_approval_reference,"qorg_route_approved_by":x.qorg_route_approved_by,"qorg_route_approved_on":x.qorg_route_approved_on})
 else:
  method_name=doc.qorg_procurement_method;spec=_method(method_name)
  if not method_name or spec.procurement_mode not in EXCEPTION_MODES:frappe.throw(_("Standalone Purchase Invoices require a Direct, Single Source, or Emergency Procurement Method."))
  _apply(doc,{"qorg_procurement_method":method_name,"qorg_route_source":"Standalone Document","qorg_route_inherited":0,"qorg_route_approval_status":doc.qorg_route_approval_status or "Pending","qorg_route_reason":doc.qorg_route_reason,"qorg_route_approval_reference":doc.qorg_route_approval_reference})
  _preserve_local_approval(doc)
  missing=[str(r.idx) for r in doc.items if not (r.get("project") or doc.get("project")) or not r.get("budget_line")]
  if missing:frappe.throw(_("Project and Budget Line are required for standalone Purchase Invoice rows: {0}").format(", ".join(missing)))
  if not doc.qorg_route_reason or not doc.qorg_route_approval_reference:frappe.throw(_("Standalone Purchase Invoices require an Exception Reason and Approval Reference."))
  if doc.docstatus==1 and doc.qorg_route_approval_status!="Approved":frappe.throw(_("Standalone Purchase Invoice route must be approved before submission."))
def validate(doc,method=None):
 if doc.doctype=="Material Request":return validate_material_request(doc,method)
 if doc.doctype=="Purchase Order":return validate_purchase_order(doc,method)
 if doc.doctype=="Purchase Invoice":return validate_purchase_invoice(doc,method)
@frappe.whitelist(methods=["POST"])
def decide(doctype,name,decision):
 frappe.only_for(("Procurement Manager","Procurement Award Approver","System Manager"))
 if doctype not in ("Material Request","Purchase Order","Purchase Invoice") or decision not in ("Approved","Rejected"):frappe.throw(_("Invalid route approval decision."))
 doc=frappe.get_doc(doctype,name);doc.check_permission("write")
 if doc.docstatus!=0 or not is_extended_procurement_enabled(doc):frappe.throw(_("Route approval requires an active procurement control and a draft document."))
 method_name=doc.get("custom_procurement_method") if doctype=="Material Request" else doc.get("qorg_procurement_method")
 if _method(method_name).procurement_mode not in EXCEPTION_MODES or (doctype!="Material Request" and _all_linked(doc,"PO" if doctype=="Purchase Order" else "PI")):
  frappe.throw(_("Only a local exception procurement route can be approved here."))
 if not doc.qorg_route_reason or not doc.qorg_route_approval_reference:frappe.throw(_("Exception Reason and Approval Reference are required."))
 doc.db_set("qorg_route_approval_status",decision);doc.db_set("qorg_route_approved_by",frappe.session.user);doc.db_set("qorg_route_approved_on",now_datetime());return {"status":decision}
