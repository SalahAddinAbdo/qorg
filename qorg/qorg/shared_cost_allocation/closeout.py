import frappe
from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
from frappe import _
from frappe.utils import cint, flt

def refresh_allocation_closeout(doc,method=None):
    if not doc.get("project") or not frappe.db.exists("DocType","Shared Cost Allocation Run"): return
    pending=frappe.db.sql("""select count(distinct r.name)
        from `tabShared Cost Allocation Run` r join `tabShared Cost Allocation Entry` e on e.parent=r.name
        where e.project=%s and (r.docstatus=0 or (r.docstatus=1 and r.run_status not in ('Posted','Reversed','Cancelled')))""",doc.project)[0][0]
    unrecovered=0
    company=frappe.db.get_value("Project",doc.project,"company")
    agreements=frappe.get_all("Funding Agreement",filters={"project":doc.project,"company":company,"docstatus":1},fields=["name","indirect_cost_percent"])
    gl_meta=frappe.get_meta("GL Entry")
    if any(flt(ag.indirect_cost_percent) for ag in agreements) and not gl_meta.has_field("budget_line"):
        frappe.throw(_("Budget Line accounting dimension is required to verify indirect cost closeout."))
    for ag in agreements:
        if not flt(ag.indirect_cost_percent):continue
        recovered=frappe.db.sql("""select coalesce(sum(e.allocated_amount),0)
            from `tabShared Cost Allocation Entry` e join `tabShared Cost Allocation Run` r on r.name=e.parent
            where r.docstatus=1 and r.run_status in ('Posted','Reversal Draft Created')
            and r.allocation_category='Indirect Cost Recovery' and e.project=%s and e.funding_agreement=%s""",(doc.project,ag.name))[0][0]
        # Use expense postings of the agreement only, not all GL legs or a
        # second copy of the entire Project's expenditure for every donor.
        if gl_meta.has_field("funding_agreement"):
            scope="coalesce(nullif(gl.funding_agreement,''),bl.funding_agreement)=%s"
        else:scope="bl.funding_agreement=%s"
        direct=frappe.db.sql(f"""select coalesce(sum(gl.debit-gl.credit),0)
            from `tabGL Entry` gl join `tabAccount` a on a.name=gl.account
            left join `tabBudget Line` bl on bl.name=gl.budget_line
            where gl.is_cancelled=0 and gl.docstatus=1 and gl.company=%s and gl.project=%s
            and a.root_type='Expense' and {scope}
            and not exists (select 1 from `tabShared Cost Allocation Run` r
              where r.allocation_category='Indirect Cost Recovery' and gl.voucher_type='Journal Entry'
              and (r.journal_entry=gl.voucher_no or r.reversal_journal_entry=gl.voucher_no))""",(company,doc.project,ag.name))[0][0]
        unrecovered+=max(0,flt(direct)*flt(ag.indirect_cost_percent)/100-flt(recovered))
    unrecovered=flt(unrecovered,2)
    if doc.meta.has_field("custom_pending_allocation_runs"): doc.custom_pending_allocation_runs=pending
    if doc.meta.has_field("custom_unrecovered_indirect_cost"): doc.custom_unrecovered_indirect_cost=unrecovered
    if doc.meta.has_field("custom_cost_allocation_closeout_status"): doc.custom_cost_allocation_closeout_status="Complete" if not pending and not unrecovered else "Pending"

    return {"pending": pending, "unrecovered": unrecovered}


def validate_allocation_closeout(doc, method=None, *, final=False):
    amounts = refresh_allocation_closeout(doc)
    company = frappe.db.get_value("Project", doc.project, "company") if doc.get("project") else None
    required = cint(get_company_effective_setting("require_allocation_before_project_closeout", company, default=1)) if company else 0
    enabled = cint(get_company_effective_setting("enable_shared_cost_allocation", company, default=0)) if company else 0
    if amounts and required and enabled and (final or doc.get("status") in ("Ready for Closure", "Approved")):
        blockers = []
        if amounts["pending"]: blockers.append(_("pending allocation runs"))
        if flt(amounts["unrecovered"]): blockers.append(_("unrecovered indirect cost"))
        if blockers:
            frappe.throw(_("Project closeout is blocked by: {0}.").format(", ".join(blockers)))


def lock_rules_after_closure(doc, method=None):
    """Compatibility hook; closure state is enforced dynamically by the engine.

    Do not supersede an allocation rule irreversibly on Project Closure.
    Cancellation and donor-approved adjustments must not destroy rule validity.
    """
    return None
