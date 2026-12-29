import frappe
import json
from frappe import _
from frappe.utils import get_datetime, now_datetime, add_to_date
from qorg.qorg.employee_mobility import actions
from qorg.qorg.employee_mobility.reconcile import compute
from qorg.qorg.employee_mobility.services import post_reconciled_usage
from qorg.qorg.employee_mobility.time_state import (is_closed, close_block_reason, validate_close, workflow_owns_closure, managed_state_values)

def _require_hr():
    if frappe.session.user!="Administrator" and not set(frappe.get_roles()) & {"HR Manager","HR User","System Manager"}:
        frappe.throw(_("Only authorized HR users can reconcile or process time permissions."),frappe.PermissionError)


@frappe.whitelist(methods=["POST"])
def reconcile(name):
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    _require_hr()
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    if doc.docstatus!=1 or is_closed(doc):frappe.throw(_("Only open submitted permissions can be reconciled."))
    if doc.ledger_entry or doc.reconciliation_status in ("Matched","Exceeded","Not Required"):
        return {"status":"already_reconciled","ledger_entry":doc.ledger_entry}
    shift=frappe.db.get_value("Shift Type",doc.shift_type,"allow_check_out_after_shift_end_time") or 0
    if doc.timing!="Full Shift" and get_datetime(now_datetime())<add_to_date(doc.shift_end,minutes=int(shift),as_datetime=True):
        frappe.throw(_("Wait until the shift and checkout window end before reconciliation."))
    if doc.timing=="Full Shift":
        if frappe.db.get_value("Time Permission Type",doc.permission_type,"type_kind")!="Official Duty":
            frappe.throw(_("Personal full-shift absence requires native leave or HR review, not an attendance correction."))
        if not doc.attendance_request or frappe.db.get_value("Attendance Request",doc.attendance_request,"docstatus")!=1:
            frappe.throw(_("Submit the linked Attendance Request before reconciling full-shift official duty."))
    values=compute(doc)
    status=values["reconciliation_status"]
    if status in ("Missing Checkin","Ambiguous"):
        values["permission_status"]="HR Review";values["processing_status"]="Pending"
        values.update(managed_state_values("HR Review"))
    else:
        chargeable=int(values.get("chargeable_minutes") or 0)
        if doc.timing=="Full Shift" and status=="Not Required":
            chargeable=int(doc.approved_minutes or 0)
        # Charge approved balance usage only, never also charge the excess.
        ledger=post_reconciled_usage(doc,min(chargeable,int(doc.approved_minutes or 0)));values["ledger_entry"]=ledger
        policy=json.loads(doc.policy_snapshot or "{}")
        excess_treatment=policy.get("excess_treatment") or "HR Review"
        if values.get("excess_minutes"):
            values["treatment"]=excess_treatment
        requires_action = bool(values.get("excess_minutes") and excess_treatment in ("Convert to Leave","Payroll Deduction","HR Review"))
        values["permission_status"] = "Action Pending" if requires_action else "Ready to Close"
        values["processing_status"] = "Pending" if requires_action else "Not Required"
        values.update(managed_state_values("Action Pending" if requires_action else "No Action"))
    frappe.db.set_value(doc.doctype,doc.name,values,update_modified=True);return values

@frappe.whitelist(methods=["POST"])
def make_attendance(name):
    _require_hr()
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    if doc.docstatus!=1 or is_closed(doc) or doc.timing!="Full Shift":frappe.throw(_("Attendance Request is only available for a submitted Full Shift permission."))
    if frappe.db.get_value("Time Permission Type",doc.permission_type,"type_kind")!="Official Duty":frappe.throw(_("Attendance Request is only available for official duty."))
    if doc.attendance_request and frappe.db.get_value("Attendance Request",doc.attendance_request,"docstatus") in (0,1):
        frappe.get_doc("Attendance Request",doc.attendance_request).check_permission("read");return doc.attendance_request
    reason=frappe.db.get_value("Time Permission Type",doc.permission_type,"attendance_reason") or "On Duty"
    existing=frappe.db.exists("Attendance Request",{"employee":doc.employee,"from_date":["<=",doc.permission_date],"to_date":[">=",doc.permission_date],"docstatus":["<",2]})
    if existing:frappe.throw(_("Attendance Request {0} already covers this employee and date.").format(existing))
    request=frappe.get_doc({"doctype":"Attendance Request","employee":doc.employee,"company":doc.company,"from_date":doc.permission_date,
        "to_date":doc.permission_date,"reason":reason,"explanation":_("Created from time permission {0}: {1}").format(doc.name,doc.reason),"shift":doc.shift_type})
    request.insert();frappe.db.set_value(doc.doctype,doc.name,"attendance_request",request.name);return request.name

@frappe.whitelist(methods=["POST"])
def make_leave(name):
    _require_hr()
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write");return actions.create_leave(doc).name
@frappe.whitelist(methods=["POST"])
def make_payroll(name):
    _require_hr()
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write");return actions.create_payroll(doc).name
@frappe.whitelist(methods=["POST"])
def waive(name,notes=None):
    _require_hr()
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write");actions.waive(doc,notes);return True


@frappe.whitelist(methods=["POST"])
def reopen_processing(name,reason):
    if frappe.session.user!="Administrator" and "HR Manager" not in frappe.get_roles():frappe.throw(_("HR Manager role required."),frappe.PermissionError)
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    if doc.docstatus!=1 or not is_closed(doc) or doc.processing_status!="Completed" or not str(reason or "").strip():
        frappe.throw(_("Only closed processed permissions can be reopened with a reason."))
    doc.add_comment("Info",_("Processing reopened: {0}").format(str(reason)))
    frappe.db.set_value(doc.doctype,doc.name,{"permission_status":"Action Pending", **managed_state_values("Action Pending")})
    return doc.name


@frappe.whitelist(methods=["POST"])
def reopen_reconciliation(name,reason):
    if frappe.session.user!="Administrator" and "HR Manager" not in frappe.get_roles():frappe.throw(_("HR Manager role required."),frappe.PermissionError)
    frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
    doc=frappe.get_doc("Employee Time Permission",name);doc.check_permission("write")
    if doc.docstatus!=1 or doc.reconciliation_status not in ("Matched","Exceeded","Not Required") or not str(reason or "").strip():
        frappe.throw(_("A reconciled permission and correction reason are required."))
    if any(dt and ref and frappe.db.exists(dt,{"name":ref,"docstatus":["<",2]}) for dt,ref in (("Leave Application",doc.leave_application),(doc.payroll_doctype,doc.payroll_reference))):
        frappe.throw(_("Reverse the processing documents before reopening reconciliation."))
    from .services import reverse_usage
    reverse_usage(doc)
    doc.add_comment("Info",_("Reconciliation reopened: {0}").format(str(reason)))
    frappe.db.set_value(doc.doctype,doc.name,{"permission_status":"HR Review", **managed_state_values("HR Review"),"reconciliation_status":"Pending","processing_status":"Pending","ledger_entry":None,"chargeable_minutes":0,"actual_minutes":0,"excess_minutes":0,"treatment":"Use Permission Balance" if frappe.db.get_value("Time Permission Type",doc.permission_type,"uses_balance") else "No Deduction","reconciled_on":None,"reconciled_by":None,"processed_on":None,"processed_by":None})
    return doc.name


@frappe.whitelist()
def get_lifecycle_actions(name):
    """Expose eligibility without changing the approval workflow."""
    doc = frappe.get_doc("Employee Time Permission", name)
    doc.check_permission("read")
    roles = set(frappe.get_roles())
    can_process = frappe.session.user == "Administrator" or bool(roles & {"HR Manager", "HR User", "System Manager"})
    return {"can_close": bool(can_process and doc.has_permission("write") and doc.docstatus == 1
                              and not is_closed(doc) and not close_block_reason(doc)
                              and not workflow_owns_closure(doc))}


@frappe.whitelist(methods=["POST"])
def close_permission(name):
    _require_hr()
    frappe.db.get_value("Employee Time Permission", name, "name", for_update=True)
    doc = frappe.get_doc("Employee Time Permission", name)
    doc.check_permission("write")
    if is_closed(doc):
        return doc.name
    if workflow_owns_closure(doc):
        frappe.throw(_("Use the configured workflow closing transition."))
    validate_close(doc)
    frappe.db.set_value(doc.doctype, doc.name, "permission_status", "Closed")
    doc.add_comment("Info", _("Time permission closed."))
    return doc.name
