import frappe
from frappe import _
from frappe.utils import getdate


def guard_permission_update(doc,method=None):
    old=doc.get_doc_before_save()
    if old:
        fields=("approved_minutes","chargeable_minutes","actual_start","actual_end","actual_minutes","excess_minutes","reconciliation_status","ledger_entry","treatment","processing_status","leave_application","payroll_reference","payroll_doctype","attendance_request")
        if any(doc.get(f)!=old.get(f) for f in fields):frappe.throw(_("Use the reconciliation and processing actions; calculated fields cannot be edited."))
    if doc.workflow_state=="Closed":
        if doc.reconciliation_status not in ("Matched","Exceeded","Not Required") or doc.processing_status not in ("Completed","Not Required","Waived"):
            frappe.throw(_("Complete reconciliation and all required processing before closing."))
        if doc.timing=="Full Shift" and (not doc.attendance_request or frappe.db.get_value("Attendance Request",doc.attendance_request,"docstatus")!=1):
            frappe.throw(_("Submitted Attendance Request is required."))
        if doc.processing_status=="Completed":
            ref=("Leave Application",doc.leave_application) if doc.treatment=="Convert to Leave" else (doc.payroll_doctype,doc.payroll_reference)
            if not all(ref) or frappe.db.get_value(ref[0],ref[1],"docstatus")!=1:frappe.throw(_("Submit the processing document before closing."))


def _sources(doc):
    if doc.doctype=="Leave Application":field="leave_application"
    elif doc.doctype=="Additional Salary":field="payroll_reference"
    elif doc.doctype=="Attendance Request":field="attendance_request"
    else:return []
    names=frappe.get_all("Employee Time Permission",filters={field:doc.name,"docstatus":1},pluck="name")
    result=[]
    for name in sorted(names):
        frappe.db.get_value("Employee Time Permission",name,"name",for_update=True)
        source=frappe.get_doc("Employee Time Permission",name)
        if field=="payroll_reference" and source.payroll_doctype!="Additional Salary":continue
        result.append((source,field))
    return result


def validate_native(doc,method=None):
    for source,field in _sources(doc):
        if source.workflow_state=="Closed":frappe.throw(_("Reopen the time permission before changing its processing document."))
        if doc.employee!=source.employee or (doc.get("company") and doc.company!=source.company):frappe.throw(_("Time permission processing identity mismatch."))
        if doc.doctype=="Leave Application":
            if not doc.half_day or getdate(doc.from_date)!=getdate(source.permission_date) or getdate(doc.to_date)!=getdate(source.permission_date) or getdate(doc.half_day_date)!=getdate(source.permission_date):
                frappe.throw(_("Leave Application must preserve the approved half-day date."))
            import json
            if doc.leave_type!=json.loads(source.policy_snapshot or "{}").get("leave_type"):frappe.throw(_("Leave type differs from the approved policy."))
        elif doc.doctype=="Additional Salary":
            import json
            from frappe.utils import flt
            policy=json.loads(source.policy_snapshot or "{}")
            expected=flt(policy.get("hourly_rate"))*flt(source.excess_minutes)/60
            if doc.type!="Deduction" or doc.salary_component!=policy.get("salary_component") or abs(flt(doc.amount)-expected)>0.01 or getdate(doc.payroll_date)!=getdate(source.permission_date):
                frappe.throw(_("Additional Salary must preserve the approved deduction."))
        elif getdate(doc.from_date)!=getdate(source.permission_date) or getdate(doc.to_date)!=getdate(source.permission_date) or doc.get("half_day"):
            frappe.throw(_("Attendance Request must match the official full-shift permission date."))


def submitted_native(doc,method=None):
    validate_native(doc)
    for source,field in _sources(doc):
        if field!="attendance_request":
            frappe.db.set_value(source.doctype,source.name,{"processing_status":"Completed","processed_on":frappe.utils.now_datetime(),"processed_by":frappe.session.user})


def guard_native_cancel(doc,method=None):
    for source,field in _sources(doc):
        if source.workflow_state=="Closed" or field=="attendance_request" and source.reconciliation_status=="Not Required":
            frappe.throw(_("Closed or reconciled permission requires controlled HR reversal first."))


def reset_native(doc,method=None):
    for source,field in _sources(doc):
        guard_native_cancel(doc)
        values={field:None}
        if field!="attendance_request":values.update(processing_status="Pending",processed_on=None,processed_by=None)
        if field=="payroll_reference":values["payroll_doctype"]=None
        frappe.db.set_value(source.doctype,source.name,values)
