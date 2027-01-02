import frappe
from frappe import _
from frappe.utils import flt, getdate

def validate_rule(doc, *, run=None):
    _clear_inapplicable_values(doc)
    if doc.effective_to and getdate(doc.effective_to) < getdate(doc.effective_from): frappe.throw(_("Effective To cannot be before Effective From."))
    if doc.source_project and doc.require_unassigned_project: frappe.throw(_("Select either a Source Project or Require Unassigned Project, not both."))
    selected_seen=set()
    for row in doc.selected_vouchers or []:
        key=(row.voucher_type,row.voucher_no)
        if key in selected_seen: frappe.throw(_("Duplicate selected voucher {0} {1} at row {2}.").format(row.voucher_type,row.voucher_no,row.idx))
        selected_seen.add(key)
    active=[r for r in doc.targets if r.allow_allocation]
    if not active: frappe.throw(_("At least one eligible allocation target is required."))
    seen=set()
    for row in active:
        for field in ("allocation_percentage","fixed_amount","driver_quantity","maximum_amount","target_cap","indirect_rate_override"):
            if flt(row.get(field))<0:
                frappe.throw(_("Allocation target values cannot be negative (row {0}).").format(row.idx))
        # Resolve the canonical funding link before comparing destinations.
        # During a run, expired targets must not invalidate a later period.
        if run is None or target_applies(row, run.posting_date):
            _validate_target(doc,row,run=run)
        key=(row.project,row.cost_center,row.budget_line,row.funding_agreement or "")
        if key in seen: frappe.throw(_("Duplicate allocation target at row {0}.").format(row.idx))
        seen.add(key)
    if doc.allocation_method=="Fixed Percentage":
        total=sum(flt(r.allocation_percentage) for r in active)
        if abs(total-100)>0.0001: frappe.throw(_("Allocation percentages must equal 100%. Current total: {0}%. Difference: {1}%.").format(total,100-total))
    elif doc.allocation_method=="Fixed Amount" and sum(flt(r.fixed_amount) for r in active)<=0: frappe.throw(_("Fixed amounts must be greater than zero."))
    elif doc.allocation_method in ("Manual Driver","Headcount","Beneficiary Count") and doc.allocation_method=="Manual Driver" and sum(flt(r.driver_quantity) for r in active)<=0: frappe.throw(_("Driver quantities must total more than zero."))
    elif doc.allocation_method=="Composite Driver":
        weights=[flt(doc.get(x)) for x in ("direct_expenditure_weight","budget_weight","headcount_weight","beneficiary_weight","manual_weight")]
        if any(weight<0 for weight in weights):frappe.throw(_("Composite driver weights cannot be negative."))
        total=sum(weights)
        if abs(total-100)>0.0001: frappe.throw(_("Composite driver weights must equal 100%. Current total: {0}%.").format(total))
    if doc.source_selection_mode=="Selected Vouchers Only" and not any(r.include for r in doc.selected_vouchers): frappe.throw(_("At least one included source voucher is required."))
    if doc.allocation_category=="Indirect Cost Recovery": _validate_indirect(doc)
    _validate_version(doc)

def target_applies(row, posting_date):
    date=getdate(posting_date)
    return (not row.target_effective_from or getdate(row.target_effective_from)<=date) and (not row.target_effective_to or getdate(row.target_effective_to)>=date)


def permits_post_closeout_adjustment(run, company):
    if not run or run.run_type!="Adjustment" or not (run.donor_approval_reference or "").strip():
        return False
    from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
    from frappe.utils import cint
    return bool(cint(get_company_effective_setting("allow_post_closeout_adjustment", company, default=0)))


def eligibility_window(*records):
    """The intersection of the approved funding and budget-line dates."""
    starts=[getdate(r.get("eligibility_start_date")) for r in records if r and r.get("eligibility_start_date")]
    ends=[getdate(r.get("eligibility_end_date")) for r in records if r and r.get("eligibility_end_date")]
    return max(starts) if starts else None, min(ends) if ends else None


def _validate_target(doc,row,*,run=None):
    if row.target_effective_to and row.target_effective_from and getdate(row.target_effective_to)<getdate(row.target_effective_from): frappe.throw(_("Target Effective To cannot be before Target Effective From at row {0}.").format(row.idx))
    project=frappe.db.get_value("Project",row.project,["company","status"],as_dict=True)
    if not project or project.company!=doc.company: frappe.throw(_("Target project at row {0} must belong to company {1}.").format(row.idx,doc.company))
    if project.status=="Cancelled":
        frappe.throw(_("Cancelled projects cannot receive an allocation."))
    closed=project.status=="Completed" or frappe.db.exists("Project Closure",{"project":row.project,"docstatus":1})
    if closed and not permits_post_closeout_adjustment(run,doc.company):
        frappe.throw(_("Project {0} is closed. Only a donor-approved post-closeout adjustment is permitted by Company settings.").format(row.project))
    bl=frappe.db.get_value("Budget Line",row.budget_line,["project","funding_agreement","is_group","status","eligibility_start_date","eligibility_end_date"],as_dict=True)
    if not bl or bl.project!=row.project: frappe.throw(_("Budget Line at row {0} does not belong to the selected Project.").format(row.idx))
    if bl.is_group or bl.status!="Approved":frappe.throw(_("Allocation target must be an approved leaf Budget Line."))
    if frappe.db.get_value("Cost Center",row.cost_center,"company")!=doc.company:frappe.throw(_("Target Cost Center must belong to the Company."))
    if row.funding_agreement and bl.funding_agreement!=row.funding_agreement:frappe.throw(_("Target Funding Agreement must match the Budget Line."))
    row.funding_agreement=bl.funding_agreement or row.funding_agreement
    if row.funding_agreement:
        fa=frappe.db.get_value("Funding Agreement",row.funding_agreement,["project","company","docstatus","donor","eligibility_start_date","eligibility_end_date","status"],as_dict=True)
        if not fa or fa.project!=row.project or fa.company!=doc.company or fa.docstatus!=1: frappe.throw(_("Funding Agreement at row {0} does not belong to the selected Project.").format(row.idx))
        if fa.status not in ("Active",): frappe.throw(_("Funding Agreement at row {0} is not active for allocation.").format(row.idx))
        row.donor=fa.donor
        row.eligibility_start_date,row.eligibility_end_date=eligibility_window(bl,fa)
    else:
        row.donor=None
        row.eligibility_start_date,row.eligibility_end_date=eligibility_window(bl)
    if row.eligibility_start_date and row.eligibility_end_date and row.eligibility_start_date>row.eligibility_end_date:
        frappe.throw(_("Budget Line and Funding Agreement eligibility periods do not overlap."))

def _validate_indirect(doc):
    if not doc.indirect_cost_expense_account or not doc.indirect_cost_recovery_account: frappe.throw(_("Indirect Cost Expense Account and Indirect Cost Recovery Account are required."))
    if flt(doc.total_recovery_cap)<0: frappe.throw(_("Total Recovery Cap cannot be negative."))
    if not doc.rate_periods: frappe.throw(_("At least one effective-dated indirect cost rate is required."))
    periods=sorted(doc.rate_periods,key=lambda x:getdate(x.effective_from))
    for i,row in enumerate(periods):
        if flt(row.period_cap)<0: frappe.throw(_("Period Cap cannot be negative."))
        if flt(row.indirect_cost_rate)<0: frappe.throw(_("Indirect cost rate cannot be negative."))
        if row.effective_to and getdate(row.effective_to)<getdate(row.effective_from): frappe.throw(_("Rate period end date cannot be before its start date."))
        if i and (not periods[i-1].effective_to or getdate(row.effective_from)<=getdate(periods[i-1].effective_to)): frappe.throw(_("Indirect cost rate periods cannot overlap."))

def _validate_version(doc):
    if doc.supersedes_rule:
        old=frappe.get_doc("Shared Cost Allocation Rule",doc.supersedes_rule)
        if old.company!=doc.company or old.allocation_category!=doc.allocation_category: frappe.throw(_("The superseded rule must have the same Company and Allocation Category."))
        if not doc.change_effective_date or not doc.change_reason: frappe.throw(_("Change Effective Date and Change Reason are required for a rule amendment."))
        if doc.change_type in ("Donor Approved Increase","Donor Approved Reduction") and not doc.donor_approval_reference: frappe.throw(_("Donor Approval Reference is required for a donor-approved change."))


def _clear_inapplicable_values(doc):
    if doc.allocation_category!="Indirect Cost Recovery":
        doc.indirect_base_method=None;doc.indirect_cost_expense_account=None;doc.indirect_cost_recovery_account=None;doc.total_recovery_cap=0;doc.exclude_shared_cost_allocations_from_base=0;doc.set("rate_periods",[])
    if doc.source_selection_mode=="Filtered GL Entries":doc.set("selected_vouchers",[])
    elif doc.source_selection_mode=="Selected Vouchers Only":doc.set("source_filters",[]);doc.voucher_types=None
    for row in doc.targets:
        if doc.allocation_method!="Fixed Percentage":row.allocation_percentage=0
        if doc.allocation_method!="Fixed Amount":row.fixed_amount=0
        if doc.allocation_method not in ("Manual Driver","Composite Driver"):row.driver_quantity=0
    if doc.allocation_method!="Composite Driver":
        for field in ("direct_expenditure_weight","budget_weight","headcount_weight","beneficiary_weight","manual_weight"):doc.set(field,0)
