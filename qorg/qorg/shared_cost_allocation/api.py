import frappe

from qorg.qorg.enterprise_foundation.effective_settings import get_company_effective_setting
from frappe import _
from frappe.utils import cint
from qorg.qorg.shared_cost_allocation.permissions import require_rule_company


@frappe.whitelist()
def get_company_defaults(company):
    if not company:return {}
    require_rule_company(company)
    row=frappe.db.get_value("Company",company,["default_currency"],as_dict=True) or {}
    row.update({
        "custom_payroll_account_group": get_company_effective_setting("payroll_account_group", company),
        "custom_require_allocation_before_project_closeout": get_company_effective_setting("require_allocation_before_project_closeout", company, default=1),
        "custom_allow_post_closeout_adjustment": get_company_effective_setting("allow_post_closeout_adjustment", company, default=0),
    })
    row.update({
        "custom_enable_shared_cost_allocation": get_company_effective_setting("enable_shared_cost_allocation", company, default=0),
        "custom_shared_cost_default_cost_center": get_company_effective_setting("shared_cost_default_cost_center", company),
        "custom_indirect_cost_expense_account": get_company_effective_setting("indirect_cost_expense_account", company),
        "custom_indirect_cost_recovery_account": get_company_effective_setting("indirect_cost_recovery_account", company),
    })
    return row

def _read_values(doctype, name, fields):
    # A linked record's name never grants read access to its financial data.
    doc = frappe.get_doc(doctype, name)
    doc.check_permission("read")
    return {field: doc.get(field) for field in fields}


@frappe.whitelist()
def get_target_defaults(project=None,budget_line=None,funding_agreement=None,company=None):
    if not frappe.has_permission("Shared Cost Allocation Rule", "read"):
        frappe.throw(_("Not permitted to read shared cost allocation rules."), frappe.PermissionError)
    if company:
        require_rule_company(company)
    result={"project":project,"budget_line":budget_line,"funding_agreement":funding_agreement}
    bl=None
    if project:
        p=_read_values("Project",project,["company","cost_center","status"])
        if company and p.get("company")!=company:frappe.throw(_("Project {0} does not belong to Company {1}.").format(project,company))
        require_rule_company(p.get("company"))
        result.update({"project_company":p.get("company"),"cost_center":p.get("cost_center"),"project_status":p.get("status")})
    if budget_line:
        bl=_read_values("Budget Line",budget_line,["project","funding_agreement","donor_currency","base_currency","eligibility_start_date","eligibility_end_date","line_cost","status","is_group"])
        if project and bl.get("project")!=project:frappe.throw(_("Budget Line does not belong to the selected Project."))
        if bl.get("project") and not project:
            target_project = _read_values("Project", bl["project"], ["company"])
            require_rule_company(target_project.get("company"))
            if company and target_project.get("company") != company:
                frappe.throw(_("Budget Line does not belong to the selected Company."))
        if bl.get("is_group"):frappe.throw(_("A group Budget Line cannot receive an allocation."))
        if funding_agreement and funding_agreement!=bl.get("funding_agreement"):frappe.throw(_("Target Funding Agreement must match the Budget Line."))
        result.update({"budget_line_project":bl.get("project"),"funding_agreement":funding_agreement or bl.get("funding_agreement"),"budget_line_status":bl.get("status"),"budget_amount":bl.get("line_cost"),"eligibility_start_date":bl.get("eligibility_start_date"),"eligibility_end_date":bl.get("eligibility_end_date")})
    agreement=result.get("funding_agreement")
    if agreement:
        fa=_read_values("Funding Agreement",agreement,["project","company","donor","agreement_currency","indirect_cost_percent","eligibility_start_date","eligibility_end_date","status","exchange_rate","exchange_rate_date","exchange_rate_source"])
        effective_project = project or result.get("budget_line_project")
        if effective_project and fa.get("project")!=effective_project:frappe.throw(_("Funding Agreement does not belong to the selected Project."))
        require_rule_company(fa.get("company"))
        if company and fa.get("company")!=company:frappe.throw(_("Funding Agreement does not belong to the selected Company."))
        from qorg.qorg.shared_cost_allocation.validation import eligibility_window
        eligible_from,eligible_to=eligibility_window(bl,fa)
        result.update({"donor":fa.get("donor"),"donor_currency":fa.get("agreement_currency"),"indirect_rate_override":fa.get("indirect_cost_percent"),"eligibility_start_date":eligible_from,"eligibility_end_date":eligible_to,"agreement_status":fa.get("status"),"donor_exchange_rate":fa.get("exchange_rate"),"exchange_rate_date":fa.get("exchange_rate_date"),"exchange_rate_source":fa.get("exchange_rate_source")})
    return result

@frappe.whitelist()
def get_rule_defaults(rule):
    if not rule:return {}
    doc=frappe.get_doc("Shared Cost Allocation Rule",rule);doc.check_permission("read")
    return {"company":doc.company,"allocation_category":doc.allocation_category,"allocation_method":doc.allocation_method,"source_cost_center":doc.source_cost_center or get_company_effective_setting("shared_cost_default_cost_center", doc.company),"period_start":doc.effective_from,"period_end":doc.effective_to,"posting_date":doc.effective_from,"currency":frappe.get_cached_value("Company",doc.company,"default_currency")}


@frappe.whitelist()
@frappe.validate_and_sanitize_search_inputs
def search_eligible_source_vouchers(doctype, txt, searchfield, start, page_len, filters):
    """Return submitted vouchers that contain at least one GL row eligible for the rule source."""
    filters = frappe.parse_json(filters) if isinstance(filters, str) else (filters or {})
    company = filters.get("company")
    voucher_type = filters.get("voucher_type") or doctype
    source_cost_center = filters.get("source_cost_center")
    source_project = filters.get("source_project")
    require_unassigned = cint(filters.get("require_unassigned_project"))
    finance_book = filters.get("finance_book")
    if not company or not voucher_type or not source_cost_center:
        return []
    require_rule_company(company)
    if not frappe.db.exists("DocType", voucher_type) or not frappe.has_permission(voucher_type, "read"):
        return []
    if source_project and require_unassigned:
        return []

    meta = frappe.get_meta(voucher_type)
    if meta.istable or meta.issingle or not meta.has_field("company"):
        return []
    # The SQL below must not return a voucher hidden by native role, user,
    # owner or permission-query restrictions. Scope before applying pagination.
    readable = frappe.get_list(voucher_type,
        filters={"company": company, "docstatus": 1, "name": ["like", f"%{txt or ''}%"]},
        pluck="name", limit_page_length=0)
    if not readable:
        return []

    conditions = [
        "gle.voucher_no in %(readable_vouchers)s",
        "gle.company = %(company)s",
        "gle.voucher_type = %(voucher_type)s",
        "gle.cost_center = %(source_cost_center)s",
        "gle.is_cancelled = 0",
        "gle.docstatus = 1",
        "(gle.debit - gle.credit) > 0.005",
        "acc.root_type = 'Expense'",
        "acc.is_group = 0",
        "gle.voucher_no like %(txt)s",
    ]
    values = {
        "company": company,
        "readable_vouchers": tuple(readable),
        "voucher_type": voucher_type,
        "source_cost_center": source_cost_center,
        "txt": f"%{txt or ''}%",
        "start": max(0, cint(start)),
        "page_len": max(1, min(cint(page_len) or 20, 100)),
    }
    if source_project:
        conditions.append("gle.project = %(source_project)s")
        values["source_project"] = source_project
    elif require_unassigned:
        conditions.append("coalesce(gle.project, '') = ''")
    conditions.append("coalesce(gle.finance_book, '') = %(finance_book)s")
    values["finance_book"] = finance_book or ""

    # Reservations in approved runs (including draft journals) also consume
    # the allocable GL balance. Reversed and cancelled allocations release it.
    remaining="""(gle.debit-gle.credit-coalesce((select sum(e.allocated_amount)
        from `tabShared Cost Allocation Entry` e join `tabShared Cost Allocation Run` r on r.name=e.parent
        where e.parenttype='Shared Cost Allocation Run' and e.source_gl_entry=gle.name
          and r.docstatus=1 and r.run_status not in ('Reversed','Failed','Cancelled')),0))"""
    conditions.append(f"{remaining} > 0.005")
    if frappe.db.exists("DocType","Cost Distribution Ledger"):
        conditions.append("""not exists (select 1 from `tabCost Distribution Ledger` d
          where d.status='Active' and d.allocation_mode='Direct'
            and (d.source_gl_entry=gle.name or
            (d.source_doctype=gle.voucher_type and d.source_document=gle.voucher_no
             and d.source_row=gle.voucher_detail_no)))""")
    if voucher_type in ("Payroll Entry","Salary Slip"):
        return []
    if voucher_type=="Journal Entry" and frappe.get_meta("Journal Entry").has_field("payroll_entry"):
        conditions.append("not exists (select 1 from `tabJournal Entry` j where j.name=gle.voucher_no and coalesce(j.payroll_entry,'')!='')")
    # Exclude allocation-generated and reversal journals to prevent circular allocation.
    conditions.append("not exists (select 1 from `tabShared Cost Allocation Run` r where r.docstatus = 1 and (r.journal_entry = gle.voucher_no or r.reversal_journal_entry = gle.voucher_no))")
    sql = f"""
        select
            gle.voucher_no,
            max(gle.posting_date) as posting_date,
            group_concat(distinct gle.account order by gle.account separator ', ') as accounts,
            round(sum({remaining}), 2) as eligible_amount
        from `tabGL Entry` gle
        inner join `tabAccount` acc on acc.name = gle.account and acc.company = gle.company
        where {' and '.join(conditions)}
        group by gle.voucher_type, gle.voucher_no
        order by max(gle.posting_date) desc, gle.voucher_no desc
        limit %(start)s, %(page_len)s
    """
    return frappe.db.sql(sql, values)
