import frappe
from frappe.utils import add_days, getdate, nowdate


def allocate_balances():
    today=getdate(nowdate())
    policies=frappe.get_all("Time Permission Policy",filters={"docstatus":1,"active":1},fields=["*"])
    for policy in policies:
        allocation=int(policy.allocation_minutes or 0)
        if not allocation or not _is_allocation_day(policy,today):continue
        event=f"allocation:{policy.reset_frequency}:{today.isoformat()}"
        for employee in _employees(policy):
            if frappe.db.exists("Time Permission Ledger",{"source_doctype":"Time Permission Policy","source_name":policy.name,"source_event":event,"employee":employee,"docstatus":1}):continue
            _post(employee,policy,today,"Periodic Allocation",allocation,event)
    expire_balances(today,policies)


def expire_balances(today=None,policies=None):
    today=getdate(today or nowdate());policies=policies or frappe.get_all("Time Permission Policy",filters={"docstatus":1,"active":1,"expiry_days":[">",0]},fields=["*"])
    for policy in policies:
        if not policy.expiry_days:continue
        for employee in _employees(policy):
            event=f"expiry:{today.isoformat()}";existing=frappe.db.exists("Time Permission Ledger",{"employee":employee,"source_name":policy.name,"source_event":event,"docstatus":1})
            if existing:continue
            cutoff=add_days(today,-int(policy.expiry_days));eligible=frappe.db.sql("""select coalesce(sum(minutes),0) from `tabTime Permission Ledger`
                where docstatus=1 and employee=%s and permission_type=%s and policy=%s and posting_date<=%s""",(employee,policy.permission_type,policy.name,cutoff),pluck=True)[0] or 0
            eligible=max(0,int(eligible));
            if not eligible:continue
            carry=min(eligible,int(policy.carry_forward_minutes or 0)) if policy.expiry_treatment=="Carry Forward" and policy.allow_carry_forward else 0
            expire=eligible-carry
            if expire:_post(employee,policy,today,"Expiry",-expire,event)
            if carry:_post(employee,policy,today,"Carry Forward",carry,f"carry:{today.isoformat()}")


def _post(employee,policy,date,entry_type,minutes,event):
    doc=frappe.get_doc({"doctype":"Time Permission Ledger","employee":employee,"posting_date":date,"permission_type":policy.permission_type,
        "entry_type":entry_type,"minutes":minutes,"company":policy.company,"policy":policy.name,"source_doctype":"Time Permission Policy",
        "source_name":policy.name,"source_event":event})
    doc.flags.ignore_permissions=True;doc.insert();doc.submit();return doc.name

def _is_allocation_day(policy,today):
    if policy.reset_frequency=="Daily":return True
    if policy.reset_frequency=="Weekly":return today.weekday()==0
    if policy.reset_frequency=="Monthly":return today.day==int(policy.allocation_day or 1)
    if policy.reset_frequency=="Yearly":return today.month==1 and today.day==1
    return False

def _employees(policy):
    filters={"status":"Active","company":policy.company}
    for field in ("branch","department","employment_type","employee"):
        value=policy.get(field)
        if value:filters["name" if field=="employee" else field]=value
    return frappe.get_all("Employee",filters=filters,pluck="name")
