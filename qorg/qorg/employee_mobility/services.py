import frappe
from frappe import _
from frappe.utils import get_datetime
from qorg.qorg.employee_mobility.policy import evaluate_policy, resolve_policy, snapshot
from qorg.qorg.employee_mobility.time_scope import non_rejected_draft_condition


def get_balance(employee, permission_type, posting_date, company):
    value=frappe.db.sql("""select coalesce(sum(minutes),0) from `tabTime Permission Ledger`
        where docstatus=1 and employee=%s and permission_type=%s and posting_date<=%s and company=%s
        and not (entry_type='Usage Reversal' and exists (
            select 1 from `tabTime Permission Ledger` original
            where original.name=`tabTime Permission Ledger`.reversal_of and original.docstatus=2))""",(employee,permission_type,posting_date,company),pluck=True)
    return int(value[0] or 0)


def reserved_minutes(doc, include_pending):
    """Only outstanding reservations: reconciled usage is already in the ledger."""
    statuses = (0, 1) if include_pending else (1,)
    marks = ",".join(["%s"] * len(statuses))
    value = frappe.db.sql(f"""select coalesce(sum(p.requested_minutes),0)
        from `tabEmployee Time Permission` p
        where p.employee=%s and p.permission_type=%s and p.company=%s and p.permission_date<=%s
          and p.docstatus in ({marks}) and p.name!=%s and {non_rejected_draft_condition('p') if include_pending else '1=1'}
          and not exists (select 1 from `tabTime Permission Ledger` l
            where l.source_doctype='Employee Time Permission' and l.source_name=p.name
              and l.source_event='reconcile' and l.docstatus=1)
          and (p.docstatus=0 or coalesce(p.reconciliation_status,'Pending') not in ('Matched','Exceeded','Not Required'))""",
        (doc.employee, doc.permission_type, doc.company, doc.permission_date, *statuses, doc.name or ""),pluck=True)
    return int(value[0] or 0)


def apply_policy(doc):
    policy=resolve_policy(doc);usage,messages=evaluate_policy(doc,policy)
    doc.policy_reference=policy.name;doc.policy_snapshot=snapshot(policy);doc.period_start,doc.period_end=usage.period_start,usage.period_end
    doc.used_minutes,doc.pending_minutes=usage.used_minutes,usage.pending_minutes;doc.balance_before=get_balance(doc.employee,doc.permission_type,doc.permission_date,doc.company)
    uses_balance=frappe.db.get_value("Time Permission Type",doc.permission_type,"uses_balance")
    if uses_balance:
        doc.remaining_minutes=doc.balance_before-reserved_minutes(doc,bool(policy.include_pending))
        doc.balance_after=doc.remaining_minutes-doc.requested_minutes
        if doc.balance_after<0:
            messages.append(_("Insufficient available permission balance."))
    else:
        doc.remaining_minutes=doc.balance_before
        doc.balance_after=doc.balance_before
    doc.within_limit=not messages;doc.limit_message="\n".join(messages)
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
    frappe.db.get_value("Employee",doc.employee,"name",for_update=True)
    existing=frappe.db.get_value("Time Permission Ledger",key,"name",for_update=True)
    if existing:return existing
    if get_balance(doc.employee,doc.permission_type,doc.permission_date,doc.company)<minutes:
        frappe.throw(_("Permission balance no longer covers the reconciled usage. HR review is required."))
    entry=frappe.get_doc({"doctype":"Time Permission Ledger","employee":doc.employee,"posting_date":doc.permission_date,
        "permission_type":doc.permission_type,"entry_type":"Approved Usage","minutes":-abs(int(minutes)),"company":doc.company,
        "policy":doc.policy_reference,"source_doctype":doc.doctype,"source_name":doc.name,"source_event":"reconcile","remarks":doc.reason})
    entry.flags.ignore_permissions=True;entry.insert();entry.submit();return entry.name


def reverse_usage(doc):
    for name in frappe.get_all("Time Permission Ledger",filters={"source_doctype":doc.doctype,"source_name":doc.name,"source_event":"reconcile","docstatus":1},pluck="name"):
        entry=frappe.get_doc("Time Permission Ledger",name)
        if frappe.db.get_value(doc.doctype,doc.name,"ledger_entry")==name:
            frappe.db.set_value(doc.doctype,doc.name,"ledger_entry",None)
        entry.flags.ignore_permissions=True
        entry.cancel()
