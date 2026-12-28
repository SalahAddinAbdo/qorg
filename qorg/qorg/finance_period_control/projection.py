import frappe
from frappe.utils import flt, now_datetime, getdate
from qorg.qorg.finance_period_control.service import resolve_budget_period, get_control_policy

def _period_allocation(line, period):
    return sum(flt(r.allocated_amount) for r in (line.get("period_allocations") or []) if r.budget_period==period)

def _actual(line, period_doc):
    from qorg.qorg.finance_period_control.actuals import actual_for_line
    return actual_for_line(period_doc.company,line.name,period_doc.from_date,period_doc.to_date,line.get("recognition_basis"))

def _commitment(line, period):
    from qorg.qorg.finance_period_control.period_balances import open_commitment_for_period
    company=line.project and frappe.db.get_value("Project",line.project,"company")
    return open_commitment_for_period(line.name,period,company)

def calculate_budget_line_projection(budget_line, posting_date=None, budget_period=None, persist=False):
    line=frappe.get_doc("Budget Line",budget_line) if isinstance(budget_line,str) else budget_line
    company=line.project and frappe.db.get_value("Project",line.project,"company")
    if not company: frappe.throw("Budget Line Project must have a Company")
    if get_control_policy(company, line.project) == "Disabled":
        return {"status":"Skipped","reason":"Period Budget Control is disabled","company":company,"project":line.project,"budget_line":line.name}
    if budget_period and not posting_date:
        posting_date=frappe.db.get_value("Budget Period",budget_period,"from_date")
    period,source=resolve_budget_period(company,posting_date or frappe.utils.today(),line.project,budget_period,False,"Budget Line","Allocation")
    from qorg.qorg.finance_period_control.currency_basis import period_allocation_base
    budget=period_allocation_base(line,period.name,frappe.get_cached_value("Company",company,"default_currency"));actual=_actual(line,period);commitment=_commitment(line,period.name)
    from qorg.qorg.finance_period_control.budget_alerts import classify
    available=budget-actual-commitment;utilization,status=classify(budget,actual,commitment)
    result={"budget_line":line.name,"budget_period":period.name,"period_source":source,"budget":budget,"actual":actual,"commitment":commitment,"available":available,"utilization":utilization,"status":status,"as_of":now_datetime()}
    if persist and getdate(period.from_date) <= getdate(frappe.utils.today()) <= getdate(period.to_date):
        previous_status=line.get("projection_status") or "Not Calculated"
        frappe.db.set_value("Budget Line",line.name,{"projected_budget_period":period.name,"projected_budget":budget,"projected_actual":actual,"projected_commitment":commitment,"projected_available":available,"projected_utilization":utilization,"projection_status":status,"projection_as_of":result["as_of"]},update_modified=False)
        from qorg.qorg.finance_period_control.budget_alerts import notify_transition
        notify_transition(result,previous_status)
    return result

@frappe.whitelist()
def get_projection(budget_line,posting_date=None,budget_period=None):
    frappe.has_permission("Budget Line","read",doc=budget_line,throw=True)
    return calculate_budget_line_projection(budget_line,posting_date,budget_period,False)

@frappe.whitelist()
def refresh_projection(budget_line,posting_date=None,budget_period=None):
    frappe.has_permission("Budget Line","write",doc=budget_line,throw=True)
    return calculate_budget_line_projection(budget_line,posting_date,budget_period,True)

def refresh_for_ledger(doc,method=None):
    if frappe.flags.in_migrate or not doc.budget_line:return
    periods={row.get("commitment_period") for row in doc.get("entries") or [] if row.get("commitment_period")}
    if doc.budget_period:periods.add(doc.budget_period)
    # A single stored projection is current-period only; historical periods
    # remain queryable without overwriting the current screen value.
    if periods:
        date=frappe.utils.today()
        company=doc.company
        current=get_control_policy(company,doc.project)
        if current!="Disabled":
            covering=frappe.get_all("Budget Period",filters={"company":company,"from_date":["<=",date],"to_date":[">=",date]},pluck="name")
            if len(covering)==1 and covering[0] in periods:
                calculate_budget_line_projection(doc.budget_line,budget_period=covering[0],persist=True)
