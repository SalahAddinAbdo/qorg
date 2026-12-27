import frappe
from frappe import _
from qorg.qorg.employee_mobility.report_utils import add_multi,donut,company_condition,summary,validate_dates
def execute(filters=None):
 f=frappe._dict(filters or {});start,end=validate_dates(f);v={"from_date":start,"to_date":end};c=[company_condition("tr",f,v,"Travel Request"),"tr.docstatus=1","date(tr.qorg_departure) between %(from_date)s and %(to_date)s"]
 operational_state = """case when tr.docstatus=2 then 'Cancelled' when tr.docstatus=0 then 'Draft'
    when tr.qorg_closed_on is not null or (tr.workflow_state='Closed' and tr.qorg_reopened_on is null) then 'Closed'
    when tr.qorg_returned=1 then 'Returned' when tr.qorg_departed=1 then 'In Progress' else 'Approved' end"""
 add_multi(c,v,"tr.qorg_branch","branches",f.branch);add_multi(c,v,"tr.employee","employees",f.employee);add_multi(c,v,"tr.qorg_project","projects",f.project);add_multi(c,v,operational_state,"states",f.workflow_state)
 if f.returned in ("Yes","No"):c.append("tr.qorg_returned=%(returned)s");v["returned"]=1 if f.returned=="Yes" else 0
 data=frappe.db.sql(f"""select tr.name,tr.employee,tr.employee_name,tr.qorg_branch branch,tr.qorg_project project,tr.qorg_departure departure,tr.qorg_return return_date,{operational_state} workflow_state,tr.qorg_returned returned,tr.qorg_approved_total approved_total,tr.qorg_funding_gap funding_gap,co.default_currency currency from `tabTravel Request` tr join `tabCompany` co on co.name=tr.company where {' and '.join(c)} order by tr.qorg_departure desc""",v,as_dict=True)
 full=[{"label":_("Travel Request"),"fieldname":"name","fieldtype":"Link","options":"Travel Request","width":145},{"label":_("Employee"),"fieldname":"employee","fieldtype":"Link","options":"Employee","width":120},{"label":_("Employee Name"),"fieldname":"employee_name","width":165},{"label":_("Branch"),"fieldname":"branch","width":110},{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":135},{"label":_("Departure"),"fieldname":"departure","fieldtype":"Datetime","width":145},{"label":_("Return"),"fieldname":"return_date","fieldtype":"Datetime","width":145},{"label":_("Operational State"),"fieldname":"workflow_state","width":125},{"label":_("Approved"),"fieldname":"approved_total","fieldtype":"Currency","options":"currency","width":105},{"label":_("Funding Gap"),"fieldname":"funding_gap","fieldtype":"Currency","options":"currency","width":105}]
 cols=full if f.view=="Full" else ([full[7],full[8],full[9]] if f.view=="Executive" else full[:8])
 states=sorted({x.workflow_state for x in data if x.workflow_state});chart=donut(states,[sum(x.workflow_state==s for x in data) for s in states],"Travel")
 summaries=[summary("Travel Requests",len(data))]
 for currency in sorted({x.currency for x in data if x.currency}):
  group=[x for x in data if x.currency==currency]
  summaries.extend([summary("Approved",sum(x.approved_total or 0 for x in group),"Green","Currency",currency),
                    summary("Funding Gap",sum(x.funding_gap or 0 for x in group),"Red","Currency",currency)])
 return cols,data,None,chart,summaries
