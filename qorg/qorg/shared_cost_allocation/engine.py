import json
import frappe
from frappe import _
from frappe.utils import flt, getdate, now_datetime, add_days, add_months, date_diff, nowdate, cint
from qorg.qorg.shared_cost_allocation.validation import validate_rule
from qorg.qorg.shared_cost_allocation.eligibility import target_applies, permits_post_closeout_adjustment
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting

PAYROLL_VOUCHERS={"Payroll Entry","Salary Slip"}

def preview_run(doc):
    if not doc.allocation_rule:return
    rule=frappe.get_doc("Shared Cost Allocation Rule",doc.allocation_rule)
    rule.check_permission("read")
    enabled=get_company_effective_setting("enable_shared_cost_allocation", rule.company, default=0)
    if not frappe.utils.cint(enabled):frappe.throw(_("Shared Cost Allocation is not enabled for Company {0}.").format(rule.company))
    if rule.docstatus!=1 or rule.status!="Active":frappe.throw(_("A submitted active allocation rule is required."))
    validate_rule(rule,run=doc);rule._allocation_date=doc.posting_date;_apply_header(doc,rule);_validate_period(doc,rule);_validate_project_statuses(doc,rule)
    _validate_adjustment(doc,rule)
    # Project-based indirect recovery must use project expenditure rather
    # than requiring an unrelated shared-cost-centre debit as a prerequisite.
    base_method=_rate_base_method(rule,_rate_for(rule,doc.posting_date)) if rule.allocation_category=="Indirect Cost Recovery" else None
    project_base=base_method is not None and base_method!="Selected Accounts and Budget Lines"
    if not doc.source_cost_center or frappe.db.get_value("Cost Center",doc.source_cost_center,"company")!=rule.company:
        frappe.throw(_("The source Cost Center must belong to the allocation Company."))
    sources=[] if project_base else _source_rows(doc,rule)
    doc.set("entries",[]);doc.source_entry_count=len(sources)
    total=max(_indirect_base(rule,doc,sources,0,method=base_method),0) if project_base else _round(sum(flt(x.available_amount) for x in sources))
    doc.source_amount=total;doc.eligible_amount=total;doc.excluded_amount=0
    if doc.run_type!="Adjustment" and rule.minimum_source_amount and total<flt(rule.minimum_source_amount):frappe.throw(_("Source amount is below the rule minimum source amount."))
    if rule.maximum_run_amount and total>flt(rule.maximum_run_amount):frappe.throw(_("Source amount exceeds the rule maximum run amount."))
    if rule.allocation_category=="Indirect Cost Recovery":_preview_indirect(doc,rule,sources,total,base=total if project_base else None)
    else:_preview_shared(doc,rule,sources,total)
    _enrich_currency_and_budget(doc,rule);doc.rule_snapshot=json.dumps(_snapshot(rule),default=str,sort_keys=True);doc.run_status="Previewed"

def _active_targets(rule):
    date=getdate(getattr(rule,"_allocation_date",rule.effective_from))
    return [r for r in rule.targets if r.allow_allocation and target_applies(r,date)]

def _rounded_parts(raw, rule, source_amount):
    amounts=[_round(value) for value in raw]
    # Only round the intended eligible amount, never the whole source if some
    # destinations are capped or ineligible. Correct upward rounding even
    # when the optional rounding-allocation behaviour is disabled.
    desired=min(_round(sum(raw)),_round(source_amount))
    difference=_round(desired-sum(amounts))
    if difference<0 or (difference>0 and rule.difference_handling=="Allocate Rounding Difference"):
        units=int(round(difference*100))
        order=(list(reversed(range(len(raw)))) if rule.get("rounding_method")=="Last Eligible Target"
               else sorted(range(len(raw)),key=lambda i:(raw[i],-i),reverse=True))
        for idx in order:
            if not units:break
            if raw[idx]<=0 or (units<0 and amounts[idx]<0.01):continue
            step=1 if units>0 else -1
            amounts[idx]=_round(amounts[idx]+step/100)
            units-=step
        if units<0:frappe.throw(_("Source rounding exceeds available amount."))
    return amounts


def _preview_shared(doc,rule,sources,total):
    targets=_target_amounts(rule,doc,total);allocated=0
    for source in sources:
        source_amount=_round(source.available_amount)
        parts=[]
        for target,target_total,basis,value in targets:
            status,message=_target_eligibility(target,doc)
            raw=source_amount*target_total/total if total and status=="Eligible" else 0
            parts.append((target,target_total,basis,value,status,message,raw))
        amounts=_rounded_parts([part[-1] for part in parts],rule,source_amount)
        for (target,target_total,basis,value,status,message,raw),amount in zip(parts,amounts):
            _append(doc,source,target,amount,target_total/total*100 if total else 0,status,message,basis,value)
            allocated+=amount
    _finish(doc,rule,total,allocated)

def _preview_indirect(doc,rule,sources,total,base=None):
    rate_row=_rate_for(rule,doc.posting_date);rate=flt(rate_row.indirect_cost_rate);base=max(_indirect_base(rule,doc,sources,total),0) if base is None else base;gross=_round(base*rate/100);cap=flt(rate_row.period_cap)
    if cap:gross=min(gross,cap)
    prior=_prior_recovery(rule,doc,rate_row);desired=_round(gross-prior) if doc.run_type=="Adjustment" else gross
    # Period ceiling and lifetime ceiling are independent; a successor rule
    # inherits recovery already consumed by its predecessor versions.
    remaining=_remaining_total_recovery(rule,doc)
    if remaining is not None and desired>0:
        desired=min(desired,remaining)
    doc.eligible_base_amount=base;doc.indirect_rate_applied=rate;doc.recovery_cap_applied=cap or flt(rule.total_recovery_cap);doc.prior_recovery_amount=prior;doc.adjustment_amount=desired if doc.run_type=="Adjustment" else 0
    targets=_target_amounts(rule,doc,abs(desired));allocated=0;synthetic=frappe._dict(name="",voucher_type="Shared Cost Allocation Run",voucher_no=doc.name or "New Run",account=rule.indirect_cost_expense_account,cost_center=rule.source_cost_center,debit=desired,credit=0,available_amount=desired)
    sign=1 if desired>=0 else -1
    for target,amount,basis,value in targets:
        amount=_round(amount*sign);effective_rate=flt(target.indirect_rate_override) or rate
        if target.indirect_rate_override:
            # Apply the rate ratio to the already-capped amount / adjustment,
            # not to the entire direct cost base again.
            if rate<=0:frappe.throw(_("The base indirect rate must be positive when a target override is used."))
            amount=_round(amount*effective_rate/rate)
        caps=[v for v in (flt(target.target_cap),flt(target.maximum_amount)) if v>0]
        target_cap=min(caps) if caps else 0
        if target_cap:amount=min(abs(amount),target_cap)*sign
        status,message=_target_eligibility(target,doc)
        if status!="Eligible":amount=0
        _append(doc,synthetic,target,amount,abs(amount)/abs(desired)*100 if desired else 0,status,message,basis,value);allocated+=amount
    if abs(_round(allocated))>abs(desired)+0.005:
        frappe.throw(_("Target recovery rates exceed the approved recovery amount or cap."))
    doc.eligible_amount=desired;_finish(doc,rule,desired,allocated)

def _rate_base_method(rule,rate_row):
    return rate_row.get("eligible_base_method") or rule.indirect_base_method


def _indirect_base(rule,doc,sources,total,method=None):
    method=method or _rate_base_method(rule,_rate_for(rule,doc.posting_date))
    if method=="Selected Accounts and Budget Lines":return total
    base=0
    exclude_types=["Indirect Cost Recovery"]
    if rule.exclude_shared_cost_allocations_from_base:
        exclude_types.append("Shared Operating Cost")
    excluded=set()
    for run in frappe.get_all("Shared Cost Allocation Run",filters={"company":rule.company,"allocation_category":["in",list(set(exclude_types))]},fields=["journal_entry","reversal_journal_entry"]):
        excluded.update(x for x in (run.journal_entry,run.reversal_journal_entry) if x)
    seen=set();eligible_count=0
    if not frappe.get_meta("GL Entry").has_field("budget_line"):
        frappe.throw(_("Budget Line accounting dimension is required for project-based indirect recovery."))
    for target in _active_targets(rule):
        filters={"company":rule.company,"project":target.project,"posting_date":["between",[doc.period_start,doc.period_end]],"is_cancelled":0,"docstatus":1}
        filters["finance_book"]=rule.finance_book or ["is","not set"]
        filters["budget_line"]=target.budget_line
        start=max(getdate(doc.period_start),getdate(target.eligibility_start_date)) if target.eligibility_start_date else getdate(doc.period_start)
        end=min(getdate(doc.period_end),getdate(target.eligibility_end_date)) if target.eligibility_end_date else getdate(doc.period_end)
        if start>end:continue
        filters["posting_date"]=["between",[start,end]]
        rows=frappe.get_all("GL Entry",filters=filters,fields=["name","debit","credit","account","voucher_type","voucher_no"])
        for row in rows:
            if row.name in seen or (row.voucher_type=="Journal Entry" and row.voucher_no in excluded):continue
            seen.add(row.name)
            if frappe.db.get_value("Account",row.account,"root_type")!="Expense":continue
            if method=="Modified Total Direct Cost" and _is_excluded_mtdc_account(row.account):continue
            eligible_count+=1
            base+=flt(row.debit)-flt(row.credit)
    doc.source_entry_count=eligible_count
    return _round(base)

def _is_excluded_mtdc_account(account):
    account_type=frappe.db.get_value("Account",account,"account_type")
    return account_type in ("Fixed Asset","Tax","Payable","Receivable")

def _budget_driver(line,company):
    from qorg.qorg.finance_period_control.currency_basis import line_rate
    budget=frappe.get_doc("Budget Line",line)
    currency=frappe.get_cached_value("Company",company,"default_currency")
    return flt(budget.line_cost)*line_rate(budget,currency)


def _driver_values(rule,doc,targets):
    method=rule.allocation_method
    values={r.name or str(r.idx):0 for r in targets}
    if method in ("Fixed Percentage","Fixed Amount","Equal Distribution","Manual Driver"):
        for r in targets:values[r.name or str(r.idx)]={"Fixed Percentage":flt(r.allocation_percentage),"Fixed Amount":flt(r.fixed_amount),"Equal Distribution":1,"Manual Driver":flt(r.driver_quantity)}[method]
        return values,method
    if method=="Direct Expenditure Ratio":
        for r in targets:values[r.name or str(r.idx)]=_project_expense(r.project,doc.period_start,doc.period_end,r.budget_line)
    elif method=="Funding or Budget Ratio":
        for r in targets:values[r.name or str(r.idx)]=_budget_driver(r.budget_line,rule.company)
    elif method=="Headcount":
        for r in targets:values[r.name or str(r.idx)]=frappe.db.count("Project Core Team Assignment",{"parent":r.project,"parenttype":"Project","parentfield":"custom_project_core_team","active":1})
    elif method=="Beneficiary Count":
        for r in targets:
            plan=frappe.db.get_value("Project Beneficiary Plan",{"project":r.project,"docstatus":["<",2]},["actual_individuals_total","planned_individuals_total"],as_dict=True) or {}
            values[r.name or str(r.idx)]=flt(plan.get("actual_individuals_total")) or flt(plan.get("planned_individuals_total"))
    elif method=="Composite Driver":
        components=[("direct",flt(rule.direct_expenditure_weight)),("budget",flt(rule.budget_weight)),("headcount",flt(rule.headcount_weight)),("beneficiary",flt(rule.beneficiary_weight)),("manual",flt(rule.manual_weight))]
        raw={}
        for r in targets:
            key=r.name or str(r.idx);raw[key]={"direct":_project_expense(r.project,doc.period_start,doc.period_end,r.budget_line),"budget":_budget_driver(r.budget_line,rule.company),"headcount":frappe.db.count("Project Core Team Assignment",{"parent":r.project,"parenttype":"Project","parentfield":"custom_project_core_team","active":1}),"manual":flt(r.driver_quantity)}
            plan=frappe.db.get_value("Project Beneficiary Plan",{"project":r.project,"docstatus":["<",2]},["actual_individuals_total","planned_individuals_total"],as_dict=True) or {};raw[key]["beneficiary"]=flt(plan.get("actual_individuals_total")) or flt(plan.get("planned_individuals_total"))
        totals={c:sum(raw[k][c] for k in raw) for c,_ in components}
        for key in raw:values[key]=sum((raw[key][c]/totals[c] if totals[c] else 0)*w for c,w in components)
    return values,method

def _project_expense(project,start,end,budget_line=None):
    filters={"project":project,"posting_date":["between",[start,end]],"is_cancelled":0,"docstatus":1};meta=frappe.get_meta("GL Entry")
    if budget_line and meta.has_field("budget_line"):filters["budget_line"]=budget_line
    return max(_round(sum(flt(r.debit)-flt(r.credit) for r in frappe.get_all("GL Entry",filters=filters,fields=["debit","credit","account"]) if frappe.db.get_value("Account",r.account,"root_type")=="Expense")),0)

def _target_amounts(rule,doc,total):
    active=_active_targets(rule);values,basis=_driver_values(rule,doc,active);den=sum(max(flt(v),0) for v in values.values())
    if not den:frappe.throw(_("The selected allocation driver produced a zero total. Enter or generate valid driver values."))
    if rule.allocation_method=="Fixed Amount" and sum(flt(r.fixed_amount) for r in active)>total+0.005:
        frappe.throw(_("Fixed target amounts exceed the available source amount."))
    result=[]
    for r in active:
        value=max(flt(values[r.name or str(r.idx)]),0)
        amount=flt(r.fixed_amount) if rule.allocation_method=="Fixed Amount" else total*value/den
        if r.maximum_amount:amount=min(amount,flt(r.maximum_amount))
        result.append((r,amount,basis,value))
    return result

def _finish(doc,rule,total,allocated):
    difference=_round(total-allocated)
    # A substantive unallocated amount is not a rounding difference.
    doc.allocated_amount=_round(allocated);doc.unallocated_amount=difference;doc.rounding_difference=0
    if abs(flt(doc.unallocated_amount))>0.005 and not rule.allow_partial_allocation:
        frappe.throw(_("The run has an unallocated amount of {0}. Resolve exceptions or allow partial allocation.").format(doc.unallocated_amount))

def _apply_header(doc,rule):
    doc.company=rule.company;doc.allocation_category=rule.allocation_category;doc.allocation_method=rule.allocation_method;doc.source_cost_center=rule.source_cost_center or get_company_effective_setting("shared_cost_default_cost_center", rule.company);doc.company_currency=frappe.get_cached_value("Company",rule.company,"default_currency")

def _validate_period(doc,rule):
    if getdate(doc.period_end)<getdate(doc.period_start):frappe.throw(_("Period End cannot be before Period Start."))
    if getdate(doc.posting_date)<getdate(doc.period_end):frappe.throw(_("Posting Date cannot be before Period End."))
    if doc.run_type=="Regular":_validate_frequency_period(rule.frequency,getdate(doc.period_start),getdate(doc.period_end))
    if getdate(doc.period_start)<getdate(rule.effective_from) or (rule.effective_to and getdate(doc.period_end)>getdate(rule.effective_to)):frappe.throw(_("The allocation period is outside the rule validity period."))

def _validate_project_statuses(doc,rule):
    allow_adjustment = permits_post_closeout_adjustment(doc,rule.company)
    for target in _active_targets(rule):
        closed=frappe.db.exists("Project Closure",{"project":target.project,"docstatus":1}) or frappe.db.get_value("Project",target.project,"status") in ("Completed","Cancelled")
        if closed and not allow_adjustment:frappe.throw(_("Project {0} is closed. Only a donor-approved post-closeout adjustment is permitted by Company settings.").format(target.project))

def _accounts(rule):
    include=[];exclude=[]
    for row in rule.source_filters:
        target=include if row.filter_type=="Include" else exclude;target.append(row.account)
        if row.include_children:
            bounds=frappe.db.get_value("Account",row.account,["lft","rgt"],as_dict=True);target.extend(frappe.get_all("Account",filters={"lft":[">",bounds.lft],"rgt":["<",bounds.rgt],"company":rule.company},pluck="name"))
    return list(set(include)),list(set(exclude))

def _source_rows(doc,rule):
    include,exclude=_accounts(rule);source_cost_center=rule.source_cost_center or get_company_effective_setting("shared_cost_default_cost_center", rule.company)
    if not source_cost_center:frappe.throw(_("Set a Source Cost Center on the rule or a Default Shared Cost Center on Company."))
    filters={"company":doc.company,"posting_date":["between",[doc.period_start,doc.period_end]],"cost_center":source_cost_center,"is_cancelled":0,"docstatus":1}
    if rule.source_project:filters["project"]=rule.source_project
    elif rule.require_unassigned_project:filters["project"]=["is","not set"]
    filters["finance_book"]=rule.finance_book or ["is","not set"]
    if not include:
        include=frappe.get_all("Account",filters={"company":rule.company,"root_type":"Expense","is_group":0},pluck="name")
    if include:filters["account"]=["in",include]
    voucher_types={x.strip() for x in (rule.voucher_types or "").split(",") if x.strip()}
    if voucher_types:filters["voucher_type"]=["in",sorted(voucher_types)]
    source_fields=["name","account","cost_center","project","finance_book","voucher_type","voucher_no","voucher_detail_no","posting_date","debit","credit"]
    rows=[] if rule.source_selection_mode=="Selected Vouchers Only" else frappe.get_all("GL Entry",filters=filters,fields=source_fields,order_by="posting_date,name")
    selected={(r.voucher_type,r.voucher_no) for r in rule.selected_vouchers if r.include}
    excluded_selected={(r.voucher_type,r.voucher_no) for r in rule.selected_vouchers if not r.include}
    if rule.source_selection_mode in ("Selected Vouchers Only","Filtered GL Entries plus Selected Vouchers") and selected:
        # Selected vouchers narrow the source population but never bypass the rule's
        # company, period, cost center, project, finance book or account safeguards.
        for voucher_type,voucher_no in selected:
            if voucher_types and voucher_type not in voucher_types:continue
            selected_filters=dict(filters)
            selected_filters["voucher_type"]=voucher_type
            selected_filters["voucher_no"]=voucher_no
            rows.extend(frappe.get_all("GL Entry",filters=selected_filters,fields=source_fields,order_by="posting_date,name"))
    submitted=frappe.get_all("Shared Cost Allocation Run",filters={"docstatus":1,"run_status":["not in",["Reversed","Failed"]],"name":["!=",doc.name or ""]},pluck="name");payroll_group=get_company_effective_setting("payroll_account_group", rule.company) if rule.exclude_payroll_accounts else None;payroll_accounts=set()
    if payroll_group:
        b=frappe.db.get_value("Account",payroll_group,["lft","rgt"],as_dict=True);payroll_accounts=set(frappe.get_all("Account",filters={"lft":[">=",b.lft],"rgt":["<=",b.rgt],"company":rule.company},pluck="name"))
    direct_gl=set();direct_sources=set()
    if frappe.db.exists("DocType","Cost Distribution Ledger"):
        for distributed in frappe.get_all("Cost Distribution Ledger",filters={"status":"Active","allocation_mode":"Direct"},fields=["source_gl_entry","source_doctype","source_document","source_row"],limit_page_length=0):
            if distributed.source_gl_entry:direct_gl.add(distributed.source_gl_entry)
            direct_sources.add((distributed.source_doctype,distributed.source_document,distributed.source_row))
    journals=set()
    for run in frappe.get_all("Shared Cost Allocation Run",filters={"company":rule.company},fields=["journal_entry","reversal_journal_entry"]):
        journals.update(x for x in (run.journal_entry,run.reversal_journal_entry) if x)
    unique={}
    for row in rows:
        if row.voucher_type=="Journal Entry" and row.voucher_no in journals:continue
        if frappe.db.get_value("Account",row.account,"root_type")!="Expense":continue
        if row.voucher_type=="Journal Entry" and frappe.get_meta("Journal Entry").has_field("payroll_entry") and frappe.db.get_value("Journal Entry",row.voucher_no,"payroll_entry"):continue
        if row.name in direct_gl or (row.voucher_type,row.voucher_no,row.get("voucher_detail_no")) in direct_sources:continue
        if rule.source_selection_mode=="Selected Vouchers Only" and (row.voucher_type,row.voucher_no) not in selected:continue
        if (row.voucher_type,row.voucher_no) in excluded_selected or row.account in exclude or row.account in payroll_accounts or row.voucher_type in PAYROLL_VOUCHERS:continue
        original=flt(row.debit)-flt(row.credit)
        prior=_previously_allocated(row.name,submitted)
        available=_round(original-prior)
        if available>0.005:row.available_amount=available;unique[row.name]=row
    if not unique and not (rule.allocation_category=="Indirect Cost Recovery" and doc.run_type=="Adjustment"):
        frappe.throw(_("No eligible General Ledger entries or remaining unallocated balances were found."))
    return list(unique.values())

def _previously_allocated(gl_entry,submitted_runs):
    if not submitted_runs:return 0
    return _round(sum(flt(x.allocated_amount) for x in frappe.get_all("Shared Cost Allocation Entry",filters={"source_gl_entry":gl_entry,"parent":["in",submitted_runs]},fields=["allocated_amount"])))

def _rate_for(rule,date):
    rows=[r for r in rule.rate_periods if getdate(r.effective_from)<=getdate(date) and (not r.effective_to or getdate(r.effective_to)>=getdate(date))]
    if len(rows)!=1:frappe.throw(_("Exactly one indirect cost rate must apply on the posting date."))
    return rows[0]

def _rule_history(rule):
    names=[]
    current=rule
    while current:
        if current.name in names:
            frappe.throw(_("Circular allocation rule version history."))
        if current.company!=rule.company or current.allocation_category!=rule.allocation_category:
            frappe.throw(_("Invalid allocation rule version history."))
        names.append(current.name)
        current=frappe.get_doc("Shared Cost Allocation Rule",current.supersedes_rule) if current.get("supersedes_rule") else None
    return names


def _recovery_usage(rule,doc,period_only=False):
    filters={"allocation_rule":["in",_rule_history(rule)],"company":rule.company,
        "allocation_category":"Indirect Cost Recovery","docstatus":1,
        "run_status":["in",["Approved","Journal Draft Created","Posted","Reversal Draft Created"]],
        "name":["!=",doc.name or ""]}
    if period_only:
        filters.update({"period_start":doc.period_start,"period_end":doc.period_end})
    total=0
    for row in frappe.get_all("Shared Cost Allocation Run",filters=filters,
                              fields=["allocated_amount","run_status","journal_entry"]):
        amount=flt(row.allocated_amount)
        # Pending negative adjustments cannot release a ceiling in advance.
        if amount<0 and (not row.journal_entry or frappe.db.get_value("Journal Entry",row.journal_entry,"docstatus")!=1):
            continue
        total+=amount
    return max(_round(total),0)


def _remaining_total_recovery(rule,doc):
    ceiling=flt(rule.total_recovery_cap)
    return max(_round(ceiling-_recovery_usage(rule,doc)),0) if ceiling>0 else None


def _prior_recovery(rule,doc,rate_row):
    if doc.run_type!="Adjustment":return 0
    # Require prior adjustments to post (or be cancelled) before recalculating
    # the same period, otherwise two drafts could both reverse the same balance.
    if frappe.db.exists("Shared Cost Allocation Run",{
            "company":rule.company,"allocation_rule":rule.name,"run_type":"Adjustment","docstatus":1,
            "name":["!=",doc.name or ""],"period_start":doc.period_start,"period_end":doc.period_end,
            "run_status":["in",["Approved","Journal Draft Created","Reversal Draft Created"]]}):
        frappe.throw(_("Post or cancel the pending adjustment for this allocation period first."))
    return _recovery_usage(rule,doc,period_only=True)


def _validate_adjustment(doc,rule):
    if doc.run_type!="Adjustment":
        if doc.adjustment_of:frappe.throw(_("Adjustment Of is only allowed for adjustment runs."))
        return
    if not doc.adjustment_of:frappe.throw(_("Adjustment Of is required for an adjustment run."))
    original=frappe.get_doc("Shared Cost Allocation Run",doc.adjustment_of)
    original.check_permission("read")
    if (original.docstatus!=1 or original.run_status!="Posted" or original.company!=rule.company or
        original.allocation_rule!=rule.name or getdate(original.period_start)!=getdate(doc.period_start) or
        getdate(original.period_end)!=getdate(doc.period_end)):
        frappe.throw(_("Adjustment must reference a posted allocation of the same rule and period."))
    if not (doc.adjustment_reason or "").strip():frappe.throw(_("Adjustment Reason is required."))


def _target_eligibility(target,doc):
    status,message=_eligibility(target,doc.posting_date)
    if status=="Eligible" and target.donor_approval_required and not (target.donor_approval_reference or doc.donor_approval_reference):
        return "Ineligible",_("Donor approval reference is required.")
    return status,message


def _validate_approved_targets(doc,rule):
    targets={(r.project,r.cost_center,r.budget_line,r.funding_agreement or ""):r for r in _active_targets(rule)}
    for entry in doc.entries:
        if not flt(entry.allocated_amount):continue
        target=targets.get((entry.project,entry.cost_center,entry.budget_line,entry.funding_agreement or ""))
        if not target:frappe.throw(_("An approved allocation target is no longer available. Cancel and recalculate the run."))
        status,message=_target_eligibility(target,doc)
        if status!="Eligible":frappe.throw(message)


def _eligibility(target,date):
    if target.eligibility_start_date and getdate(date)<getdate(target.eligibility_start_date):return "Ineligible",_("Posting date is before funding eligibility.")
    if target.eligibility_end_date and getdate(date)>getdate(target.eligibility_end_date):return "Ineligible",_("Posting date is after funding eligibility.")
    return "Eligible",""

def _append(doc,source,target,amount,percent,status,message,basis,value):
    doc.append("entries",{"source_reference":source.name or source.voucher_no,"entry_type":"Indirect Recovery" if doc.allocation_category=="Indirect Cost Recovery" and doc.run_type!="Adjustment" else ("Adjustment" if doc.run_type=="Adjustment" else "Source Allocation"),"source_gl_entry":source.name or None,"source_voucher_type":source.voucher_type,"source_voucher":source.voucher_no,"source_account":source.account,"source_cost_center":source.cost_center,"source_project":source.get("project"),"source_amount":flt(source.available_amount),"project":target.project,"cost_center":target.cost_center,"budget_line":target.budget_line,"funding_agreement":target.funding_agreement,"donor":target.donor,"allocation_percentage":percent,"allocated_amount":amount,"driver_basis":basis,"driver_value":value,"eligibility_status":status,"exception_message":message})

def _check_budget(doc,rule,lock=False):
    from qorg.qorg.payroll_workforce_allocation.eligibility import available_budget
    lines=sorted({r.budget_line for r in doc.entries if flt(r.allocated_amount)})
    if lock:
        for line in lines:
            frappe.db.get_value("Budget Line",line,"name",for_update=True)
    snapshots={line:available_budget(line,posting_date=doc.posting_date,
        reference_doctype="Journal Entry",transaction_type="Actual",exclude_shared_run=doc.name) for line in lines}
    balances={line:snapshot["available"] for line,snapshot in snapshots.items()}
    over=0;blocked=0
    for row in doc.entries:
        if not flt(row.allocated_amount):
            row.budget_status="Not Checked"
            continue
        before=balances[row.budget_line]
        after=_round(before-max(flt(row.allocated_amount),0))
        balances[row.budget_line]=after
        row.budget_available_before=_round(before);row.budget_available_after=after
        row.budget_status="Within Budget" if after>=-0.005 else "Over Budget"
        if row.budget_status=="Over Budget" and flt(row.allocated_amount)>0:
            over+=1
            if not rule.allow_budget_override or snapshots[row.budget_line].get("policy")=="Stop":
                blocked+=1
                row.eligibility_status="Exception";row.exception_message=_("Allocation exceeds the available Budget Line amount.")
    doc.over_budget_entries=over
    if blocked:
        frappe.throw(_("{0} allocation entries exceed their Budget Line availability.").format(blocked))


def _enrich_currency_and_budget(doc,rule):
    donor_totals={}
    for row in doc.entries:
        row.company_currency=doc.company_currency;row.allocated_company_amount=row.allocated_amount
        fa=frappe.db.get_value("Funding Agreement",row.funding_agreement,["agreement_currency","exchange_rate","exchange_rate_type","manual_rate_approval_reference","exchange_rate_source"],as_dict=True) if row.funding_agreement else None
        row.donor_currency=fa.agreement_currency if fa else doc.company_currency
        if fa and row.donor_currency!=doc.company_currency:
            from qorg.qorg.finance_budget_grants.currency import exchange_rate
            row.donor_exchange_rate=exchange_rate(row.donor_currency,doc.company_currency,doc.posting_date,fa.exchange_rate_type,fa.exchange_rate,fa.manual_rate_approval_reference,fa.exchange_rate_source)
        else:row.donor_exchange_rate=1
        row.allocated_donor_amount=_round(flt(row.allocated_amount)/(row.donor_exchange_rate or 1))
        donor_totals[row.donor_currency]=donor_totals.get(row.donor_currency,0)+row.allocated_donor_amount
    doc.donor_currency_total=_round(next(iter(donor_totals.values()))) if len(donor_totals)==1 else 0
    _check_budget(doc,rule)

def _round(value):return flt(value,2)
def _snapshot(rule):return {"rule":rule.name,"version":rule.rule_version,"category":rule.allocation_category,"method":rule.allocation_method,"source_mode":rule.source_selection_mode,"effective_from":rule.effective_from,"effective_to":rule.effective_to,"targets":[{"project":r.project,"budget_line":r.budget_line,"funding_agreement":r.funding_agreement,"percentage":r.allocation_percentage,"fixed_amount":r.fixed_amount,"driver":r.driver_quantity,"from":r.target_effective_from,"to":r.target_effective_to} for r in rule.targets if r.allow_allocation],"rates":[{"from":r.effective_from,"to":r.effective_to,"rate":r.indirect_cost_rate,"cap":r.period_cap,"base_method":_rate_base_method(rule,r),"approval":r.donor_approval_reference} for r in rule.rate_periods]}

def prepare_submission(doc):
    # Serialize source consumption across rules in the same Company, including
    # regular runs created directly rather than through the convenience button.
    company=frappe.db.get_value("Shared Cost Allocation Rule",doc.allocation_rule,"company")
    frappe.db.get_value("Company",company,"name",for_update=True)
    rule=frappe.get_doc("Shared Cost Allocation Rule",doc.allocation_rule)
    if doc.run_type=="Regular" or (rule.allocation_category=="Indirect Cost Recovery" and doc.run_type=="Final Closeout"):
        run_type_filter=["in",["Regular","Final Closeout"]] if rule.allocation_category=="Indirect Cost Recovery" else "Regular"
        conflict=frappe.db.exists("Shared Cost Allocation Run",{"allocation_rule":doc.allocation_rule,"run_type":run_type_filter,
            "name":["!=",doc.name],"docstatus":1,"run_status":["not in",["Failed","Reversed"]],
            "period_start":["<=",doc.period_end],"period_end":[">=",doc.period_start]})
        if conflict:frappe.throw(_("A submitted allocation run already covers this period: {0}.").format(conflict))
    preview_run(doc)
    if not flt(doc.allocated_amount):
        frappe.throw(_("No eligible amount can be posted. Review allocation exceptions."))
    rule=frappe.get_doc("Shared Cost Allocation Rule",doc.allocation_rule)
    _check_budget(doc,rule,lock=True)


def _build_journal(doc,rule):

    if abs(flt(doc.unallocated_amount))>0.005 and not rule.allow_partial_allocation:frappe.throw(_("The allocation is not fully balanced."))
    je=frappe.new_doc("Journal Entry");je.company=doc.company;je.posting_date=doc.posting_date;je.voucher_type="Journal Entry";je.user_remark=_("{0} allocation {1}").format(doc.allocation_category,doc.name);meta=frappe.get_meta("Journal Entry Account");grouped={}
    je.finance_book=rule.finance_book
    from qorg.qorg.payroll_workforce_allocation.dimensions import active_dimensions, resolve_dimensions
    dimension_fields=sorted({d.fieldname for d in active_dimensions()}|{"project","cost_center","budget_line","funding_agreement"})
    dimension_fields=[f for f in dimension_fields if meta.has_field(f)]
    gl_meta=frappe.get_meta("GL Entry")
    if rule.allocation_category=="Indirect Cost Recovery":
        for row in doc.entries:
            if not flt(row.allocated_amount):continue
            value=abs(flt(row.allocated_amount));account={"account":rule.indirect_cost_expense_account,"cost_center":row.cost_center,"project":row.project};account["debit_in_account_currency" if flt(row.allocated_amount)>0 else "credit_in_account_currency"]=value
            if meta.has_field("budget_line"):account["budget_line"]=row.budget_line
            if meta.has_field("funding_agreement"):account["funding_agreement"]=row.funding_agreement
            account.update(resolve_dimensions(row,doc.company,account["account"]))
            for f in ("funding_agreement","budget_line"):
                if meta.has_field(f):account[f]=row.get(f)
            je.append("accounts",account)
        recovery={"account":rule.indirect_cost_recovery_account,"cost_center":doc.source_cost_center};recovery["credit_in_account_currency" if flt(doc.allocated_amount)>0 else "debit_in_account_currency"]=abs(flt(doc.allocated_amount));je.append("accounts",recovery)
    else:
        for row in doc.entries:
            if flt(row.allocated_amount)<=0:continue
            source=frappe.get_doc("GL Entry",row.source_gl_entry)
            if source.is_cancelled or source.company!=doc.company or source.account!=row.source_account or (source.get("finance_book") or "")!=(rule.finance_book or ""):
                frappe.throw(_("The source GL Entry changed. Cancel the unposted allocation and create a new one."))
            dims=tuple((f,source.get(f) or None) for f in dimension_fields if gl_meta.has_field(f))
            key=(row.source_account,dims)
            grouped[key]=grouped.get(key,0)+flt(row.allocated_amount)
            account={"account":row.source_account,"debit_in_account_currency":row.allocated_amount}
            account.update(resolve_dimensions(row,doc.company,row.source_account))
            for f in ("funding_agreement","budget_line"):
                if meta.has_field(f):account[f]=row.get(f)
            je.append("accounts",account)
        for (account,dims),amount in grouped.items():
            je.append("accounts",{"account":account,"credit_in_account_currency":amount,**dict(dims)})
    for account in je.accounts:
        if frappe.db.get_value("Account",account.account,"account_currency")!=doc.company_currency:
            frappe.throw(_("Shared cost allocation requires company-currency accounts: {0}.").format(account.account))
    return je


def post_run(doc):
    rule=frappe.get_doc("Shared Cost Allocation Rule",doc.allocation_rule)
    if doc.journal_entry:frappe.throw(_("An allocation journal is already linked."))
    je=_build_journal(doc,rule)
    if je.meta.has_field("custom_qorg_source_doctype"):je.custom_qorg_source_doctype="Shared Cost Allocation Run"
    if je.meta.has_field("custom_qorg_source_name"):je.custom_qorg_source_name=doc.name
    je.insert()
    if je.meta.has_field("custom_qorg_source_hash"):
        je.db_set("custom_qorg_source_hash",_journal_hash(je),update_modified=False)
    doc.db_set("journal_entry",je.name,update_modified=False);doc.db_set("run_status","Journal Draft Created",update_modified=False);doc.db_set("processed_on",now_datetime(),update_modified=False);doc.db_set("processed_by",frappe.session.user,update_modified=False);doc.db_set("reconciliation_status","Pending",update_modified=False)
    for row in doc.entries:row.db_set("journal_entry",je.name,update_modified=False)

def _journal_vector(doc, reverse=False):
    from qorg.qorg.payroll_workforce_allocation.dimensions import active_dimensions
    meta=frappe.get_meta("Journal Entry Account")
    fields=sorted({"account","project","cost_center","funding_agreement","budget_line","party_type","party",
        "reference_type","reference_name",*(d.fieldname for d in active_dimensions())})
    fields=[f for f in fields if meta.has_field(f)]
    groups={}
    for row in doc.accounts:
        key=tuple(str(row.get(f) or "") for f in fields)
        debit,credit=flt(row.debit_in_account_currency),flt(row.credit_in_account_currency)
        if reverse:debit,credit=credit,debit
        old=groups.get(key,(0,0))
        groups[key]=(_round(old[0]+debit),_round(old[1]+credit))
    return sorted((key,*values) for key,values in groups.items())


def _journal_hash(doc):
    import hashlib
    payload=[doc.company,str(doc.posting_date),doc.get("finance_book") or "",doc.voucher_type,_journal_vector(doc)]
    return hashlib.sha256(json.dumps(payload,sort_keys=True,default=str).encode()).hexdigest()


def validate_linked_journal(doc,method=None):
    if int(doc.docstatus)!=1:return
    original_run=frappe.db.get_value("Shared Cost Allocation Run",{"journal_entry":doc.name},"name")
    reversal_run=frappe.db.get_value("Shared Cost Allocation Run",{"reversal_journal_entry":doc.name},"name")
    if not original_run and not reversal_run:
        if doc.get("custom_qorg_source_doctype")=="Shared Cost Allocation Run":
            frappe.throw(_("Only the linked allocation Journal Entry can be submitted."))
        return
    frappe.db.get_value("Company",doc.company,"name",for_update=True)
    run=frappe.get_doc("Shared Cost Allocation Run",original_run or reversal_run,for_update=True)
    if run.docstatus!=1 or run.company!=doc.company:
        frappe.throw(_("The allocation run must be submitted in the same Company."))
    if reversal_run:
        _check_dependent_adjustments(run)
        original=frappe.get_doc("Journal Entry",run.journal_entry)
        if run.run_status!="Reversal Draft Created" or original.docstatus!=1 or doc.get("finance_book")!=original.get("finance_book") or _journal_vector(doc)!=_journal_vector(original,reverse=True):
            frappe.throw(_("The reversal Journal Entry must exactly reverse the posted allocation."))
        return
    if run.run_status!="Journal Draft Created":
        frappe.throw(_("The allocation run is not awaiting Journal Entry submission."))
    rule=frappe.get_doc("Shared Cost Allocation Rule",run.allocation_rule)
    if doc.get("custom_qorg_source_hash"):
        if doc.custom_qorg_source_hash!=_journal_hash(doc):
            frappe.throw(_("The allocation Journal Entry changed after generation. Delete it and recreate the allocation."))
    expected=_build_journal(run,rule)
    if str(doc.posting_date)!=str(expected.posting_date) or (doc.get("finance_book") or "")!=(expected.get("finance_book") or "") or _journal_vector(doc)!=_journal_vector(expected):
        frappe.throw(_("The allocation Journal Entry differs from its approved allocation. Recreate it."))
    # Recheck approved destination eligibility and source balances at actual posting.
    validate_rule(rule,run=run)
    rule._allocation_date=run.posting_date
    _validate_project_statuses(run,rule)
    _validate_approved_targets(run,rule)
    _validate_adjustment(run,rule)
    _check_budget(run,rule,lock=True)
    if rule.allocation_category=="Indirect Cost Recovery":
        _validate_indirect_base_at_posting(run,rule)
        remaining=_remaining_total_recovery(rule,run)
        if remaining is not None and flt(run.allocated_amount)>remaining+0.005:
            frappe.throw(_("The approved indirect recovery exceeds the remaining total recovery cap."))
    _validate_run_sources(run)


def _validate_indirect_base_at_posting(run,rule):
    rate=_rate_for(rule,run.posting_date)
    method=_rate_base_method(rule,rate)
    sources=_source_rows(run,rule) if method=="Selected Accounts and Budget Lines" else []
    base=max(_indirect_base(rule,run,sources,_round(sum(flt(r.available_amount) for r in sources)),method=method),0)
    if abs(base-flt(run.eligible_base_amount))>0.005:
        frappe.throw(_("The eligible indirect cost base has changed. Cancel and recalculate the approved allocation before posting."))


def _validate_run_sources(run):
    submitted=frappe.get_all("Shared Cost Allocation Run",filters={"company":run.company,"docstatus":1,
        "run_status":["not in",["Reversed","Failed"]],"name":["!=",run.name]},pluck="name")
    amounts={}
    for row in run.entries:
        if row.source_gl_entry:
            amounts[row.source_gl_entry]=amounts.get(row.source_gl_entry,0)+flt(row.allocated_amount)
    for name,amount in amounts.items():
        source=frappe.get_doc("GL Entry",name,for_update=True)
        if source.is_cancelled or source.docstatus!=1 or source.company!=run.company or amount>_round(flt(source.debit)-flt(source.credit)-_previously_allocated(name,submitted))+0.005:
            frappe.throw(_("The source GL Entry {0} no longer has sufficient allocable balance.").format(name))
        if frappe.db.exists("DocType","Cost Distribution Ledger"):
            scope={"status":"Active","allocation_mode":"Direct"}
            direct=frappe.db.exists("Cost Distribution Ledger",{**scope,"source_gl_entry":name})
            if not direct and source.voucher_detail_no:
                direct=frappe.db.exists("Cost Distribution Ledger",{**scope,"source_doctype":source.voucher_type,
                    "source_document":source.voucher_no,"source_row":source.voucher_detail_no})
            if direct:frappe.throw(_("Source GL Entry {0} has been directly distributed. Cancel and recalculate this allocation.").format(name))


def before_cancel_linked_journal(doc,method=None):
    run=frappe.db.get_value("Shared Cost Allocation Run",{"journal_entry":doc.name},"name")
    if run:
        frappe.throw(_("Use the allocation run reversal or controlled cancellation action instead of cancelling its original journal directly."))
    reversed_run=frappe.db.get_value("Shared Cost Allocation Run",{"reversal_journal_entry":doc.name},"name")
    if reversed_run:
        source=frappe.get_doc("Shared Cost Allocation Run",reversed_run,for_update=True)
        if source.docstatus!=1:
            frappe.throw(_("Cannot cancel a reversal after its allocation run was cancelled."))
        frappe.throw(_("A posted allocation reversal is final. Create a new allocation run if the expense must be allocated again."))


def _check_dependent_adjustments(run):
    if frappe.db.exists("Shared Cost Allocation Run",{"adjustment_of":run.name,"docstatus":1,
            "run_status":["not in",["Reversed","Failed","Cancelled"]]}):
        frappe.throw(_("Reverse or cancel the dependent adjustments before reversing the original allocation."))


def reverse_run(doc):
    _check_dependent_adjustments(doc)
    if doc.journal_entry and frappe.db.get_value("Journal Entry",doc.journal_entry,"docstatus") == 0:
        frappe.throw(_("Delete the linked draft Journal Entry before cancelling the allocation run."))
    if doc.journal_entry and frappe.db.get_value("Journal Entry",doc.journal_entry,"docstatus") == 1 and not (
        doc.reversal_journal_entry and frappe.db.get_value("Journal Entry",doc.reversal_journal_entry,"docstatus")==1):
        frappe.throw(_("A posted allocation run is reversed through a separate draft reversal Journal Entry. Use Create Draft Reversal Entry, review and submit the reversal, then the run will be marked Reversed automatically."))
    doc.db_set("run_status","Reversed",update_modified=False)
    doc.db_set("reconciliation_status","Reversed",update_modified=False)

@frappe.whitelist(methods=["POST"])
def create_draft_reversal_entry(run_name, posting_date=None, reason=None):
    company=frappe.db.get_value("Shared Cost Allocation Run",run_name,"company")
    frappe.db.get_value("Company",company,"name",for_update=True)
    run=frappe.get_doc("Shared Cost Allocation Run",run_name,for_update=True);run.check_permission("write")
    _check_dependent_adjustments(run)
    if run.docstatus != 1 or run.run_status != "Posted":frappe.throw(_("Only a posted allocation run can create a reversal entry."))
    if not run.journal_entry:frappe.throw(_("No posted Journal Entry is linked to this run."))
    original=frappe.get_doc("Journal Entry",run.journal_entry)
    if original.docstatus != 1:frappe.throw(_("The linked Journal Entry must be submitted before reversal."))
    if run.reversal_journal_entry:
        existing_status=frappe.db.get_value("Journal Entry",run.reversal_journal_entry,"docstatus")
        if existing_status in (0,1):return run.reversal_journal_entry
    if not frappe.has_permission("Journal Entry","create"):frappe.throw(_("Not permitted to create Journal Entry."),frappe.PermissionError)
    reversal=frappe.new_doc("Journal Entry")
    reversal.company=original.company
    reversal.posting_date=posting_date or nowdate()
    reversal.voucher_type=original.voucher_type or "Journal Entry"
    reversal.finance_book=original.finance_book
    reversal.multi_currency=original.multi_currency
    reversal.cheque_no=original.cheque_no
    reversal.cheque_date=original.cheque_date
    reversal.user_remark=_("Draft reversal of allocation Journal Entry {0} for run {1}. Reason: {2}").format(original.name,run.name,reason or _("Reversal requested"))
    account_meta=frappe.get_meta("Journal Entry Account")
    system_fields={"name","owner","creation","modified","modified_by","docstatus","idx","parent","parentfield","parenttype","doctype"}
    money_fields={"debit","credit","debit_in_account_currency","credit_in_account_currency"}
    for source in original.accounts:
        values={}
        for df in account_meta.fields:
            if df.fieldname in system_fields or df.fieldname in money_fields or df.fieldtype in ("Section Break","Column Break","Tab Break","HTML","Button","Table"):continue
            values[df.fieldname]=source.get(df.fieldname)
        values.update({
            "debit_in_account_currency":flt(source.credit_in_account_currency),
            "credit_in_account_currency":flt(source.debit_in_account_currency),
            "debit":flt(source.credit),
            "credit":flt(source.debit),
        })
        reversal.append("accounts",values)
    meta=frappe.get_meta("Journal Entry")
    if meta.has_field("custom_qorg_source_doctype"):reversal.custom_qorg_source_doctype="Shared Cost Allocation Run"
    if meta.has_field("custom_qorg_source_name"):reversal.custom_qorg_source_name=run.name
    if meta.has_field("custom_qorg_source_hash"):reversal.custom_qorg_source_hash="REVERSAL:"+run.name+":"+original.name
    reversal.insert()
    run.db_set("reversal_journal_entry",reversal.name,update_modified=False)
    run.db_set("run_status","Reversal Draft Created",update_modified=False)
    run.db_set("reconciliation_status","Pending Reversal",update_modified=False)
    return reversal.name


@frappe.whitelist()
def get_allocation_run_defaults(source_rule):
    source = frappe.get_doc("Shared Cost Allocation Rule", source_rule)
    source.check_permission("read")
    _validate_runnable_rule(source)
    if not frappe.has_permission("Shared Cost Allocation Run", "create"):
        frappe.throw(_("Not permitted to create a Shared Cost Allocation Run."), frappe.PermissionError)

    latest = frappe.get_all(
        "Shared Cost Allocation Run",
        filters={"allocation_rule": source.name, "run_type": "Regular", "docstatus": ["<", 2], "run_status": ["not in", ["Reversed", "Failed"]]},
        fields=["name", "period_end", "docstatus", "run_status"],
        order_by="period_end desc, creation desc",
        limit=1,
    )
    start = getdate(source.effective_from)
    if latest and latest[0].period_end:
        start = max(start, add_days(getdate(latest[0].period_end), 1))
    if source.effective_to and start > getdate(source.effective_to):
        frappe.throw(_("No unprocessed period remains within this rule's effective dates. Create a changed rule for the next period or open an existing run."))
    end = _suggest_period_end(start, source.frequency, source.effective_to)
    return {
        "period_start": start,
        "period_end": end,
        "posting_date": end,
        "frequency": source.frequency,
        "effective_from": source.effective_from,
        "effective_to": source.effective_to,
        "latest_run": latest[0].name if latest else None,
    }


@frappe.whitelist()
def create_allocation_run(source_rule, period_start, period_end, posting_date):
    source = frappe.get_doc("Shared Cost Allocation Rule", source_rule)
    source.check_permission("read")
    _validate_runnable_rule(source)
    if not frappe.has_permission("Shared Cost Allocation Run", "create"):
        frappe.throw(_("Not permitted to create a Shared Cost Allocation Run."), frappe.PermissionError)

    frappe.db.get_value("Company",source.company,"name",for_update=True)
    start, end, posting = getdate(period_start), getdate(period_end), getdate(posting_date)
    if end < start:
        frappe.throw(_("Period End cannot be before Period Start."))
    if start < getdate(source.effective_from) or (source.effective_to and end > getdate(source.effective_to)):
        frappe.throw(_("The run period must be within the rule effective period {0} to {1}.").format(
            source.effective_from, source.effective_to or _("Open End")
        ))
    _validate_frequency_period(source.frequency, start, end)

    overlapping = frappe.db.sql(
        """
        select name, docstatus, run_status, period_start, period_end
        from `tabShared Cost Allocation Run`
        where allocation_rule=%s and run_type='Regular' and docstatus < 2
          and run_status not in ('Reversed','Failed')
          and period_start <= %s and period_end >= %s
        order by docstatus desc, creation desc
        limit 1
        """,
        (source.name, end, start), as_dict=True,
    )
    if overlapping:
        row = overlapping[0]
        if row.docstatus == 0 and getdate(row.period_start) == start and getdate(row.period_end) == end:
            frappe.get_doc("Shared Cost Allocation Run",row.name).check_permission("read")
            return {"name": row.name, "existing": 1, "message": _("The existing draft run was opened.")}
        frappe.throw(_("Run {0} already overlaps this period ({1} to {2}). Open the existing run or create an Adjustment from the posted run.").format(
            frappe.bold(row.name), row.period_start, row.period_end
        ))

    doc = frappe.new_doc("Shared Cost Allocation Run")
    doc.update({
        "allocation_rule": source.name,
        "company": source.company,
        "allocation_category": source.allocation_category,
        "allocation_method": source.allocation_method,
        "run_type": "Regular",
        "period_start": start,
        "period_end": end,
        "posting_date": posting,
        "source_cost_center": source.source_cost_center or get_company_effective_setting("shared_cost_default_cost_center", source.company),
        "company_currency": frappe.get_cached_value("Company", source.company, "default_currency"),
        "run_status": "Draft",
    })
    doc.insert()
    return {"name": doc.name, "existing": 0, "message": _("Allocation Run {0} was created.").format(doc.name)}


def _validate_runnable_rule(source):
    if source.docstatus != 1 or source.status != "Active":
        frappe.throw(_("Only a submitted Active rule can create an Allocation Run."))
    if source.effective_to and getdate(source.effective_to) < getdate():
        # Historical rules remain runnable for their own unprocessed periods; do not block them here.
        pass


def _suggest_period_end(start, frequency, effective_to=None):
    if frequency == "Monthly":
        end = add_days(add_months(start, 1), -1)
    elif frequency == "Quarterly":
        end = add_days(add_months(start, 3), -1)
    elif frequency == "Annual":
        end = add_days(add_months(start, 12), -1)
    else:
        end = getdate(effective_to) if effective_to else start
    return min(end, getdate(effective_to)) if effective_to else end


def _validate_frequency_period(frequency, start, end):
    maximum_days = {"Monthly": 31, "Quarterly": 92, "Annual": 366}.get(frequency)
    if maximum_days and date_diff(end, start) + 1 > maximum_days:
        frappe.throw(_("A {0} Regular Run cannot exceed {1} days.").format(frequency, maximum_days))

@frappe.whitelist(methods=["POST"])
def create_changed_rule(source_rule,change_type="Prospective Change",change_effective_date=None,change_reason=None,donor_approval_reference=None):
    source=frappe.get_doc("Shared Cost Allocation Rule",source_rule);source.check_permission("read")
    if source.docstatus!=1 or source.status!="Active":frappe.throw(_("Only a submitted active rule can be superseded."))
    if not change_effective_date or not (change_reason or "").strip():frappe.throw(_("Change Effective Date and Change Reason are required."))
    if not frappe.has_permission("Shared Cost Allocation Rule","create"):frappe.throw(_("Not permitted to create an allocation rule."),frappe.PermissionError)
    doc=frappe.copy_doc(source);doc.name=None;doc.docstatus=0;doc.status="Draft";doc.supersedes_rule=source.name;doc.change_type=change_type;doc.change_effective_date=change_effective_date;doc.change_reason=change_reason;doc.donor_approval_reference=donor_approval_reference;doc.supersession_snapshot=None;doc.effective_from=change_effective_date or source.effective_from;doc.effective_to=None;doc.rule_version=_next_version(source.rule_version);doc.amended_from=None;doc.insert();return doc.name

def _next_version(value):
    try:major,minor=(str(value or "1.0").split(".")+["0"])[:2];return f"{int(major)}.{int(minor)+1}"
    except Exception:return "2.0"


@frappe.whitelist()
def get_allocation_rollback_options(run_name):
    run=frappe.get_doc("Shared Cost Allocation Run",run_name);run.check_permission("read")
    policy=get_company_effective_setting("posted_allocation_rollback_policy", run.company) or "Reversal Entry Only"
    allowed,reason=_controlled_cancellation_eligibility(run,policy,throw=False)
    return {"policy":policy,"controlled_cancellation_allowed":1 if allowed else 0,"controlled_cancellation_reason":reason,"reversal_allowed":1 if run.docstatus==1 and run.run_status=="Posted" else 0}


def _controlled_cancellation_eligibility(run,policy=None,throw=True):
    policy=policy or get_company_effective_setting("posted_allocation_rollback_policy", run.company) or "Reversal Entry Only"
    reason=None
    if policy=="Reversal Entry Only":reason=_("Company policy requires a reversal entry.")
    elif policy=="Administrator Controlled" and "System Manager" not in frappe.get_roles():reason=_("Only a System Manager may use controlled cancellation under the company policy.")
    elif run.docstatus!=1 or run.run_status!="Posted":reason=_("Only a posted allocation run can be cancelled with its original Journal Entry.")
    elif run.run_type=="Final Closeout":reason=_("Final Closeout runs must be reversed, not cancelled.")
    elif not run.journal_entry or frappe.db.get_value("Journal Entry",run.journal_entry,"docstatus")!=1:reason=_("The original Journal Entry is not submitted.")
    elif run.reversal_journal_entry and frappe.db.get_value("Journal Entry",run.reversal_journal_entry,"docstatus") in (0,1):reason=_("A reversal Journal Entry already exists. Complete or cancel it first.")
    else:
        days=cint(get_company_effective_setting("original_cancellation_within_days", run.company) or 0)
        if days and date_diff(nowdate(),run.posting_date)>days:reason=_("The original cancellation window of {0} days has expired.").format(days)
        frozen=frappe.get_cached_value("Company",run.company,"accounts_frozen_till")
        if not reason and frozen and getdate(run.posting_date)<=getdate(frozen):reason=_("Accounts are frozen through {0}.").format(frozen)
        later=frappe.db.exists("Shared Cost Allocation Run",{"allocation_rule":run.allocation_rule,"docstatus":1,"run_status":["not in",["Reversed","Failed"]],"period_start":[">",run.period_end]})
        if not reason and later:reason=_("A later submitted allocation run depends on this rule sequence.")
    if reason and throw:frappe.throw(reason)
    return (not reason),reason


@frappe.whitelist(methods=["POST"])
def controlled_cancel_allocation_run(run_name,reason):
    run=frappe.get_doc("Shared Cost Allocation Run",run_name,for_update=True);run.check_permission("cancel")
    journal=frappe.get_doc("Journal Entry",run.journal_entry) if run.journal_entry else None
    if not journal or not journal.has_permission("cancel"):frappe.throw(_("Not permitted to cancel the linked Journal Entry."),frappe.PermissionError)
    policy=get_company_effective_setting("posted_allocation_rollback_policy", run.company) or "Reversal Entry Only"
    _controlled_cancellation_eligibility(run,policy,throw=True)
    _check_dependent_adjustments(run)
    require_reason=cint(get_company_effective_setting("require_allocation_cancellation_reason", run.company))
    if require_reason and not (reason or "").strip():frappe.throw(_("Rollback Reason is required."))
    original_journal=run.journal_entry
    entry_names=frappe.get_all("Shared Cost Allocation Entry",filters={"parent":run.name,"parenttype":"Shared Cost Allocation Run"},pluck="name")
    # Break only the circular links inside the current database transaction.
    frappe.db.set_value("Shared Cost Allocation Run",run.name,"journal_entry",None,update_modified=False)
    for entry_name in entry_names:
        frappe.db.set_value("Shared Cost Allocation Entry",entry_name,"journal_entry",None,update_modified=False)
    journal.flags.ignore_links=True
    journal.cancel()
    run.reload();run.flags.ignore_workflow=True;run.flags.ignore_links=True;run.cancel()
    audit={"journal_entry":original_journal,"run_status":"Cancelled","reconciliation_status":"Reversed","custom_rollback_method":"Controlled Cancellation","custom_rollback_reason":reason,"custom_rollback_by":frappe.session.user,"custom_rollback_on":now_datetime()}
    frappe.db.set_value("Shared Cost Allocation Run",run.name,audit,update_modified=False)
    for entry_name in entry_names:
        frappe.db.set_value("Shared Cost Allocation Entry",entry_name,"journal_entry",original_journal,update_modified=False)
    return {"run":run.name,"journal_entry":original_journal,"method":"Controlled Cancellation"}


@frappe.whitelist(methods=["POST"])
def delete_draft_allocation_journal(run_name, journal_kind="Original"):
    if journal_kind not in ("Original", "Reversal"):
        frappe.throw(_("Invalid allocation journal kind."))
    run=frappe.get_doc("Shared Cost Allocation Run",run_name,for_update=True)
    run.check_permission("write")
    if run.docstatus != 1:
        frappe.throw(_("The allocation run must be submitted before managing its generated draft Journal Entry."))
    is_reversal = journal_kind == "Reversal"
    fieldname = "reversal_journal_entry" if is_reversal else "journal_entry"
    journal_name = run.get(fieldname)
    if not journal_name:
        frappe.throw(_("No draft Journal Entry is linked in {0}.").format(fieldname))
    journal = frappe.get_doc("Journal Entry",journal_name)
    journal.check_permission("delete")
    if journal.docstatus != 0:
        frappe.throw(_("Only a draft Journal Entry can be deleted. Submitted entries must be cancelled or reversed according to Company policy."))

    entry_names = frappe.get_all(
        "Shared Cost Allocation Entry",
        filters={"parent": run.name, "parenttype": "Shared Cost Allocation Run"},
        pluck="name",
    )
    frappe.db.set_value("Shared Cost Allocation Run",run.name,fieldname,None,update_modified=False)
    if not is_reversal:
        for entry_name in entry_names:
            frappe.db.set_value("Shared Cost Allocation Entry",entry_name,"journal_entry",None,update_modified=False)
    journal.flags.ignore_links=True
    frappe.delete_doc("Journal Entry",journal.name,ignore_permissions=False,force=True)

    if is_reversal:
        values={"run_status":"Posted","reconciliation_status":"Matched"}
    else:
        values={"run_status":"Approved","reconciliation_status":"Pending"}
    frappe.db.set_value("Shared Cost Allocation Run",run.name,values,update_modified=False)
    return {"run":run.name,"deleted_journal_entry":journal_name,"journal_kind":journal_kind}


@frappe.whitelist(methods=["POST"])
def recreate_allocation_journal(run_name):
    """Recreate only the journal, never recalculate an approved run."""
    company = frappe.db.get_value("Shared Cost Allocation Run", run_name, "company")
    frappe.db.get_value("Company", company, "name", for_update=True)
    run = frappe.get_doc("Shared Cost Allocation Run", run_name, for_update=True)
    run.check_permission("write")
    if run.docstatus != 1 or run.run_status != "Approved" or run.journal_entry:
        frappe.throw(_("Only an approved allocation without an original journal can be recreated."))
    if not frappe.has_permission("Journal Entry", "create"):
        frappe.throw(_("Not permitted to create a Journal Entry."), frappe.PermissionError)
    rule = frappe.get_doc("Shared Cost Allocation Rule", run.allocation_rule)
    if rule.docstatus != 1:
        frappe.throw(_("The allocation rule is no longer submitted."))
    _validate_period(run, rule)
    validate_rule(rule,run=run)
    rule._allocation_date = run.posting_date
    _validate_project_statuses(run, rule)
    _validate_approved_targets(run,rule)
    _validate_adjustment(run,rule)
    _validate_run_sources(run)
    _check_budget(run, rule, lock=True)
    post_run(run)
    return run.journal_entry


def guard_allocated_source(doc, method=None):
    """Protect source GL vouchers from cancellation or native return while allocated."""
    voucher = doc.get("return_against") if method == "before_submit" and doc.get("is_return") else (
        doc.name if method != "before_submit" else None)
    if not voucher or not doc.get("company"):
        return
    if not frappe.db.exists("DocType", "Shared Cost Allocation Entry"):
        return
    if not frappe.db.exists("GL Entry", {"voucher_type": doc.doctype, "voucher_no": voucher}):
        return
    frappe.db.get_value("Company", doc.company, "name", for_update=True)
    linked = frappe.db.sql("""
        SELECT r.name FROM `tabShared Cost Allocation Entry` e
        JOIN `tabShared Cost Allocation Run` r ON r.name = e.parent
        WHERE e.parenttype = 'Shared Cost Allocation Run'
          AND e.source_voucher_type = %s AND e.source_voucher = %s
          AND e.source_gl_entry IS NOT NULL AND e.source_gl_entry != ''
          AND e.allocated_amount != 0 AND r.docstatus = 1
          AND r.run_status NOT IN ('Reversed', 'Failed', 'Cancelled')
        LIMIT 1 FOR UPDATE
    """, (doc.doctype, voucher))
    if linked:
        frappe.throw(_("Reverse or cancel allocation {0} before cancelling or returning its source voucher.").format(linked[0][0]))
