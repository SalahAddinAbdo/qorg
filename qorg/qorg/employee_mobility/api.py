import frappe
from frappe import _
from qorg.qorg.employee_mobility import actions
from qorg.qorg.employee_mobility.reconcile import compute
from qorg.qorg.employee_mobility.services import post_reconciled_usage

@frappe.whitelist()
def reconcile(name):
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    if doc.docstatus!=1:frappe.throw(_("Only submitted permissions can be reconciled."))
    if doc.ledger_entry:return {"status":"already_reconciled","ledger_entry":doc.ledger_entry}
    values=compute(doc)
    status=values["reconciliation_status"]
    if status in ("Missing Checkin","Ambiguous"):
        values["workflow_state"]="HR Review";values["processing_status"]="Pending"
    else:
        chargeable=int(values.get("chargeable_minutes") or doc.approved_minutes or 0)
        ledger=post_reconciled_usage(doc,chargeable);values["ledger_entry"]=ledger
        values["workflow_state"]="Action Pending" if doc.treatment in ("Convert to Leave","Payroll Deduction","HR Review") or values.get("excess_minutes") else "No Action"
        values["processing_status"]="Pending" if values["workflow_state"]=="Action Pending" else "Not Required"
    frappe.db.set_value(doc.doctype,doc.name,values,update_modified=True);return values

@frappe.whitelist()
def make_attendance(name):
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    if doc.docstatus!=1 or doc.timing!="Full Shift":frappe.throw(_("Attendance Request is only available for a submitted Full Shift permission."))
    if doc.attendance_request:return doc.attendance_request
    reason=frappe.db.get_value("Time Permission Type",doc.permission_type,"attendance_reason") or "On Duty"
    existing=frappe.db.exists("Attendance Request",{"employee":doc.employee,"from_date":doc.permission_date,"to_date":doc.permission_date,"docstatus":["<",2]})
    if existing:frappe.throw(_("Attendance Request {0} already covers this employee and date.").format(existing))
    request=frappe.get_doc({"doctype":"Attendance Request","employee":doc.employee,"company":doc.company,"from_date":doc.permission_date,
        "to_date":doc.permission_date,"reason":reason,"explanation":_("Created from time permission {0}: {1}").format(doc.name,doc.reason),"shift":doc.shift_type})
    request.insert();frappe.db.set_value(doc.doctype,doc.name,"attendance_request",request.name);return request.name

@frappe.whitelist()
def make_leave(name):
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write");return actions.create_leave(doc).name
@frappe.whitelist()
def make_payroll(name):
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write");return actions.create_payroll(doc).name
@frappe.whitelist()
def waive(name,notes=None):
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write");actions.waive(doc,notes);return True
