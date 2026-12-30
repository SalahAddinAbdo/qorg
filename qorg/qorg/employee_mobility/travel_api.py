import frappe
from frappe import _
from frappe.utils import now_datetime,nowdate
from qorg.qorg.employee_mobility.notification_dispatch import report_due_date
from qorg.qorg.employee_mobility import travel_finance, travel_state
@frappe.whitelist(methods=["POST"])
def mark_returned(name):
 doc=travel_finance._request(name,"write",lock=True)
 if not travel_state.can_return(doc):frappe.throw(_("Travel must depart before returning."))
 if not doc.qorg_returned:
  frappe.db.set_value(doc.doctype,doc.name,{"qorg_returned":1,"qorg_actual_return":now_datetime()},update_modified=True)
 # Returning changes the settlement predicate even when there are no payments.
 # Recalculate now, not when the user next opens the form or clicks Refresh.
 travel_finance._store_settlement(doc.reload())
 return True
@frappe.whitelist()
def get_advance_options(name):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("read");return travel_finance.advance_options(name)
@frappe.whitelist(methods=["POST"])
def make_advance(name,currency=None):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("read")
 if doc.docstatus!=1:frappe.throw(_("Submit the Travel Request before creating an advance."))
 options=travel_finance.advance_options(name)
 if not currency:
  if len(options)!=1:frappe.throw(_("Select an advance currency."))
  currency=options[0]["currency"]
 return travel_finance.make_advance(doc,currency).name
@frappe.whitelist()
def get_claim_options(name):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("read");return travel_finance.claim_options(name)
@frappe.whitelist(methods=["POST"])
def make_claim(name,currency=None,report=None):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("read")
 if doc.docstatus!=1 or not doc.qorg_returned:frappe.throw(_("Travel must be returned before creating an Expense Claim."))
 options=[row for row in travel_finance.claim_options(name) if not row["exists"]]
 if not currency:
  if len(options)!=1:frappe.throw(_("Select an Expense Claim currency."))
  currency=options[0]["currency"]
 return travel_finance.make_claim(doc,currency,report).name
@frappe.whitelist(methods=["POST"])
def make_payment(reference_doctype,reference_name,purpose,travel_request,travel_report=None,party_amount=None):
 return travel_finance.payment_entry(reference_doctype,reference_name,purpose,travel_request,travel_report,party_amount).as_dict()
@frappe.whitelist(methods=["POST"])
def refresh_settlement(name):
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("write");return travel_finance.settlement(name)
@frappe.whitelist(methods=["POST"])
def make_report(name):
 request=travel_finance._request(name,"write",lock=True)
 if not travel_state.can_claim(request):frappe.throw(_("Mark the submitted Travel Request returned first."))
 existing=frappe.db.exists("Travel Report",{"travel_request":name,"docstatus":["<",2]})
 if existing:
  frappe.get_doc("Travel Report",existing).check_permission("read")
  if request.qorg_travel_report != existing:
   frappe.db.set_value(request.doctype,request.name,"qorg_travel_report",existing)
  return existing
 settings=frappe.get_single("Travel Settings")
 report=frappe.get_doc({"doctype":"Travel Report","travel_request":name,"employee":request.employee,"company":request.company,
  "project":request.qorg_project,"report_date":nowdate(),"actual_departure":request.qorg_actual_departure or request.qorg_departure,
  "actual_return":request.qorg_actual_return or request.qorg_return,"actual_origin":request.qorg_origin,"actual_destination":request.qorg_destination,
  "report_due":report_due_date(request.qorg_actual_return or nowdate(),settings.report_due_days)})
 for row in request.qorg_assignments or []:report.append("results",{"travel_task":row.name,"task_date":row.task_date,"activity":row.activity,"planned_output":row.expected_output,"owner_user":row.responsible_person})
 report.insert();return report.name


@frappe.whitelist(methods=["POST"])
def mark_departed(name):
 doc=travel_finance._request(name,"write",lock=True)
 if not travel_state.can_depart(doc):frappe.throw(_("Only an Approved submitted Travel Request can depart."))
 if doc.qorg_departed:return {"qorg_departed":1,"qorg_actual_departure":doc.qorg_actual_departure}
 settings=frappe.get_single("Travel Settings")
 if doc.qorg_vehicle_required and settings.require_vehicle_request:
  if not doc.qorg_vehicle_request or not frappe.db.exists("Vehicle Request",{"name":doc.qorg_vehicle_request,"travel_request":doc.name,"company":doc.company,"docstatus":1}):
   frappe.throw(_("Submit the linked Vehicle Request before departure."))
 values={"qorg_departed":1,"qorg_actual_departure":now_datetime()};frappe.db.set_value(doc.doctype,doc.name,values,update_modified=True);return values

@frappe.whitelist(methods=["POST"])
def make_vehicle_request(name):
 doc=travel_finance._request(name,"write",lock=True)
 if not travel_state.can_depart(doc):frappe.throw(_("Approve the Travel Request before creating a Vehicle Request."))
 if not doc.qorg_vehicle_required:frappe.throw(_("This Travel Request does not require an organization vehicle."))
 existing=frappe.db.exists("Vehicle Request",{"travel_request":name,"docstatus":["<",2]})
 if existing:
  frappe.get_doc("Vehicle Request",existing).check_permission("read")
  frappe.db.set_value(doc.doctype,doc.name,"qorg_vehicle_request",existing);return existing
 request=frappe.get_doc({"doctype":"Vehicle Request","requester":doc.employee,"request_date":nowdate(),"company":doc.company,"branch":doc.qorg_branch,
  "department":doc.qorg_department,"request_purpose":doc.description or doc.purpose_of_travel,"travel_request":doc.name,"project":doc.qorg_project,
  "task":doc.qorg_task,"required_from":doc.qorg_departure,"required_until":doc.qorg_return,"origin":doc.qorg_origin,"destination":doc.qorg_destination,
  "capacity_required":max(1,len(doc.qorg_companions or [])+1),"driver_required":doc.qorg_driver_required,
  "security_requirements":doc.qorg_logistics_notes if doc.qorg_security_required else None})
 for idx,row in enumerate(doc.itinerary or [],1):request.append("route",{"sequence":idx,"planned_departure":row.departure_date,"origin":row.travel_from,"destination":row.travel_to,"planned_arrival":row.arrival_date,"purpose":doc.description})
 request.append("passengers",{"passenger_type":"Employee","employee":doc.employee,"full_name":doc.employee_name,"travel_role":"Traveler","mobile":doc.cell_number})
 for row in doc.qorg_companions or []:request.append("passengers",{"passenger_type":row.companion_type,"employee":row.employee,"external_person":row.external_person,"full_name":row.full_name,"organization":row.organization,"travel_role":row.role,"mobile":row.mobile,"emergency_contact":row.emergency_contact})
 request.insert();frappe.db.set_value(doc.doctype,doc.name,"qorg_vehicle_request",request.name);return request.name

@frappe.whitelist()
def closure_check(name):
 from qorg.qorg.employee_mobility.travel_workflow import closure_snapshot
 doc=frappe.get_doc("Travel Request",name);doc.check_permission("read");return closure_snapshot(name)
@frappe.whitelist(methods=["POST"])
def close_travel(name):
 from qorg.qorg.employee_mobility.travel_workflow import close_travel as close
 return close(name)
@frappe.whitelist(methods=["POST"])
def reopen_travel(name,reason):
 from qorg.qorg.employee_mobility.travel_workflow import reopen_travel as reopen
 return reopen(name,reason)
