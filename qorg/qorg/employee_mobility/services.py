import frappe
from frappe import _
from frappe.utils import get_datetime
from qorg.qorg.employee_mobility.policy import evaluate_policy, resolve_policy, snapshot


def get_balance(employee, permission_type, posting_date):
    value=frappe.db.sql("""select coalesce(sum(minutes),0) from `tabTime Permission Ledger`
        where docstatus=1 and employee=%s and permission_type=%s and posting_date<=%s""",(employee,permission_type,posting_date),pluck=True)
    return int(value[0] or 0)


def apply_policy(doc):
    policy=resolve_policy(doc);usage,messages=evaluate_policy(doc,policy)
    doc.policy_reference=policy.name;doc.policy_snapshot=snapshot(policy);doc.period_start,doc.period_end=usage.period_start,usage.period_end
    doc.used_minutes,doc.pending_minutes=usage.used_minutes,usage.pending_minutes;doc.balance_before=get_balance(doc.employee,doc.permission_type,doc.permission_date)
    doc.remaining_minutes=doc.balance_before-usage.used_minutes-usage.pending_minutes;doc.balance_after=doc.remaining_minutes-doc.requested_minutes
    doc.within_limit=not messages;doc.limit_message="\n".join(messages)
    uses_balance=frappe.db.get_value("Time Permission Type",doc.permission_type,"uses_balance")
    doc.treatment="Use Permission Balance" if uses_balance else "No Deduction";doc.approved_minutes=doc.requested_minutes if doc.within_limit else 0
    if messages:frappe.throw(_("Permission policy limits were exceeded:<br>{0}").format("<br>".join(messages)))


def set_shift_snapshot(doc):
    from hrms.hr.doctype.shift_assignment.shift_assignment import get_employee_shift
    shift=get_employee_shift(doc.employee,get_datetime(doc.permitted_from),consider_default_shift=True)
    if not shift:frappe.throw(_("No Shift Assignment or Default Shift was found for this time."))
    doc.shift_type,doc.shift_start,doc.shift_end=shift.shift_type,shift.start_datetime,shift.end_datetime
    doc.shift_assignment=getattr(shift,"shift_assignment",None)


def post_reconciled_usage(doc,minutes):
    if doc.treatment!="Use Permission Balance" or minutes<=0:return None
    key={"source_doctype":doc.doctype,"source_name":doc.name,"source_event":"reconcile","docstatus":1}
    existing=frappe.db.exists("Time Permission Ledger",key)
    if existing:return existing
    entry=frappe.get_doc({"doctype":"Time Permission Ledger","employee":doc.employee,"posting_date":doc.permission_date,
        "permission_type":doc.permission_type,"entry_type":"Approved Usage","minutes":-abs(int(minutes)),"company":doc.company,
        "policy":doc.policy_reference,"source_doctype":doc.doctype,"source_name":doc.name,"source_event":"reconcile","remarks":doc.reason})
    entry.flags.ignore_permissions=True;entry.insert();entry.submit();return entry.name


def reverse_usage(doc):
    for name in frappe.get_all("Time Permission Ledger",filters={"source_doctype":doc.doctype,"source_name":doc.name,"source_event":"reconcile","docstatus":1},pluck="name"):
        frappe.get_doc("Time Permission Ledger",name).cancel()
