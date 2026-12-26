import frappe
from frappe import _
from qorg.qorg.employee_mobility.report_utils import add_multi,bar,company_condition,summary
def execute(filters=None):
 f=frappe._dict(filters or {});v={"as_on":f.as_on};c=[company_condition("l",f,v,"Time Permission Ledger"),"l.docstatus=1","l.posting_date<=%(as_on)s","not (l.entry_type='Usage Reversal' and exists (select 1 from `tabTime Permission Ledger` original where original.name=l.reversal_of and original.docstatus=2))"]
 add_multi(c,v,"e.branch","branches",f.branch);add_multi(c,v,"e.department","departments",f.department);add_multi(c,v,"l.employee","employees",f.employee);add_multi(c,v,"l.permission_type","types",f.permission_type)
 data=frappe.db.sql(f"""select l.employee,e.employee_name,e.branch,e.department,l.permission_type,sum(l.minutes) balance from `tabTime Permission Ledger` l left join `tabEmployee` e on e.name=l.employee where {' and '.join(c)} group by l.employee,e.employee_name,e.branch,e.department,l.permission_type order by e.employee_name""",v,as_dict=True)
 full=[{"label":_("Employee"),"fieldname":"employee","fieldtype":"Link","options":"Employee","width":130},{"label":_("Employee Name"),"fieldname":"employee_name","width":180},{"label":_("Branch"),"fieldname":"branch","width":120},{"label":_("Department"),"fieldname":"department","width":140},{"label":_("Permission Type"),"fieldname":"permission_type","fieldtype":"Link","options":"Time Permission Type","width":145},{"label":_("Balance"),"fieldname":"balance","fieldtype":"Int","width":95}]
 cols=full if f.view=="Full" else ([full[2],full[3],full[5]] if f.view=="Executive" else full)
 chart=bar([x.employee_name or x.employee for x in data[:10]],[x.balance or 0 for x in data[:10]],"Balance")
 return cols,data,None,chart,[summary("Employees",len({x.employee for x in data})),summary("Net Balance",sum(x.balance or 0 for x in data),"Green")]
