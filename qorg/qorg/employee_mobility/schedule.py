import frappe
from frappe.utils import add_days, getdate, nowdate
from .policy import resolve_policy
from .services import reserved_minutes


def _effective_pairs(today, policies):
    """Choose the same effective policy as request validation; no overlapping allocations."""
    pairs=set()
    for policy in policies:
        if getdate(policy.effective_from)>today or (policy.effective_to and getdate(policy.effective_to)<today):continue
        if not frappe.db.exists("Time Permission Type",{"name":policy.permission_type,"active":1,"uses_balance":1}):continue
        for employee in _employees(policy):pairs.add((employee,policy.company,policy.permission_type))
    for employee,company,permission_type in sorted(pairs):
        frappe.db.get_value("Employee",employee,"name",for_update=True)
        context=frappe._dict(employee=employee,company=company,permission_type=permission_type,permission_date=today,name="")
        yield context,resolve_policy(context)


def allocate_balances():
    today=getdate(nowdate())
    policies=frappe.get_all("Time Permission Policy",filters={"docstatus":1,"active":1},fields=["*"])
    for context,policy in _effective_pairs(today,policies):
        allocation=int(policy.allocation_minutes or 0)
        if allocation>0 and _is_allocation_day(policy,today):
            event=f"allocation:{policy.reset_frequency}:{today.isoformat()}"
            # Across all policies for the same balance, not just the current policy.
            if not frappe.db.exists("Time Permission Ledger",{"source_doctype":"Time Permission Policy","employee":context.employee,"company":context.company,"permission_type":context.permission_type,"entry_type":"Periodic Allocation","posting_date":today,"docstatus":1}):
                _post(context.employee,policy,today,"Periodic Allocation",allocation,event)
        _expire_one(context,policy,today)


def expire_balances(today=None,policies=None):
    today=getdate(today or nowdate())
    if policies is None:policies=frappe.get_all("Time Permission Policy",filters={"docstatus":1,"active":1},fields=["*"])
    for context,policy in _effective_pairs(today,policies):_expire_one(context,policy,today)


def _remaining_lots(rows):
    """Consume oldest remaining credits first, including previous expiry and usage."""
    lots=[];debt=0
    for row in rows:
        amount=int(row.minutes or 0)
        if amount>0:
            amount_after_debt=max(0,amount-debt);debt=max(0,debt-amount)
            if amount_after_debt:lots.append([getdate(row.posting_date),amount_after_debt,row.policy])
        elif amount<0:
            outstanding=-amount
            for lot in lots:
                used=min(lot[1],outstanding);lot[1]-=used;outstanding-=used
                if not outstanding:break
            debt+=outstanding
    return lots


def _expiry_amount(rows, policy, cutoff, reserved):
    lots=_remaining_lots(rows)
    eligible=sum(lot[1] for lot in lots if lot[0]<=cutoff and lot[2]==policy.name)
    balance=sum(lot[1] for lot in lots)
    # The existing ledger lacks per-lot expiry lineage. Do not expire across different
    # effective policies automatically; review historical balances before migration.
    if any(lot[1] and lot[2]!=policy.name for lot in lots):return 0
    carry=min(eligible,int(policy.carry_forward_minutes or 0)) if policy.expiry_treatment=="Carry Forward" and policy.allow_carry_forward else 0
    # Retain carry in the existing balance; posting a positive Carry Forward would
    # credit it twice. Also protect outstanding requests against expiry.
    return max(0,min(eligible-carry,balance-max(0,reserved)))


def _expire_one(context,policy,today):
    if not policy.expiry_days:return
    event=f"expiry:{today.isoformat()}"
    if frappe.db.exists("Time Permission Ledger",{"employee":context.employee,"company":context.company,"permission_type":context.permission_type,"source_event":event,"docstatus":1}):return
    rows=frappe.db.sql("""select posting_date,minutes,policy from `tabTime Permission Ledger`
        where docstatus=1 and employee=%s and company=%s and permission_type=%s and posting_date<=%s
        and not (entry_type='Usage Reversal' and exists (select 1 from `tabTime Permission Ledger` original
        where original.name=`tabTime Permission Ledger`.reversal_of and original.docstatus=2))
        order by posting_date,creation,name""",(context.employee,context.company,context.permission_type,today),as_dict=True)
    context.permission_date=getdate("9999-12-31")
    reserved=reserved_minutes(context,True)
    expiry=_expiry_amount(rows,policy,getdate(add_days(today,-int(policy.expiry_days))),reserved)
    if expiry:_post(context.employee,policy,today,"Expiry",-expiry,event)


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
