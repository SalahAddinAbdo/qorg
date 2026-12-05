from __future__ import annotations
from qorg.qorg.project_management.report_link_titles import finalize_report_result
import re
import frappe
from frappe import _
from frappe.utils import flt, nowdate

def _sort_key(name):
    match=re.search(r"-BL\.([0-9.]+)",str(name or ""))
    if not match:return (0,(),str(name or ""))
    return (1,tuple(int(x) for x in match.group(1).split(".") if x.isdigit()),str(name or ""))


def _normalize_multiselect(value):
    if not value:
        return []
    if isinstance(value, str):
        text=value.strip()
        if not text:
            return []
        if text.startswith("["):
            try:
                value=frappe.parse_json(text)
            except Exception:
                value=[text]
        else:
            value=[text]
    if not isinstance(value, (list, tuple, set)):
        value=[value]
    return list(dict.fromkeys(str(item).strip() for item in value if str(item).strip()))

def _budget_line_scopes(lines, project, selected_lines):
    project_names={row.name for row in lines if not project or row.project==project}
    selected_lines=_normalize_multiselect(selected_lines)
    if not selected_lines:
        return project_names, project_names
    if not project:
        frappe.throw(_("Select a Project before selecting Budget Lines."))
    by_name={row.name:row for row in lines}
    data_scope=set()
    display_scope=set()
    invalid=[]
    for selected_name in selected_lines:
        selected=by_name.get(selected_name)
        if not selected or selected.project!=project or selected.lft is None or selected.rgt is None:
            invalid.append(selected_name)
            continue
        for candidate in lines:
            if (candidate.project==project and candidate.lft is not None and candidate.rgt is not None
                    and candidate.lft>=selected.lft and candidate.rgt<=selected.rgt):
                data_scope.add(candidate.name)
        current=selected_name
        visited=set()
        while current and current not in visited:
            visited.add(current)
            row=by_name.get(current)
            if not row or row.project!=project:
                break
            display_scope.add(current)
            current=row.parent_budget_line
    if invalid:
        frappe.throw(_("One or more selected Budget Lines do not belong to the selected Project or have an invalid tree position: {0}").format(", ".join(invalid)))
    display_scope.update(data_scope)
    return data_scope, display_scope

def execute_legacy(filters=None):
    filters=frappe._dict(filters or {})
    company=filters.get("company"); project=filters.get("project")
    from_date=filters.get("from_date") or "1900-01-01"; to_date=filters.get("to_date") or nowdate()
    if not company:return [],[],_("Select a Company."),None,[]
    if from_date>to_date:frappe.throw(_("From Date cannot be later than To Date."))
    currency=frappe.db.get_value("Company",company,"default_currency")
    show_account_column=int(filters.get("show_account_column") or 0)
    show_account_details=int(filters.get("show_account_details") if filters.get("show_account_details") is not None else 1)
    if not show_account_column:show_account_details=0
    columns=[{"label":_("Budget Line"),"fieldname":"budget_line","fieldtype":"Link","options":"Budget Line","width":330 if show_account_column else 600,"sticky":True}]
    if show_account_column:
        columns.append({"label":_("Account"),"fieldname":"account","fieldtype":"Link","options":"Account","width":270,"sticky":True})
    columns.extend([
      {"label":_("Budget Amount"),"fieldname":"budget_amount","fieldtype":"Currency","options":"currency","width":135},
      {"label":_("Actual Expense"),"fieldname":"actual_amount","fieldtype":"Currency","options":"currency","width":135},
      {"label":_("Available Balance"),"fieldname":"variance","fieldtype":"Currency","options":"currency","width":140},
      {"label":_("Utilization %"),"fieldname":"utilization_percentage","fieldtype":"Percent","width":110},
      {"label":_("Performance Status"),"fieldname":"performance_status","fieldtype":"Data","width":155},
    ])
    lines=frappe.get_all("Budget Line",fields=["name","parent_budget_line","is_group","project","line_cost","lft","rgt"],order_by="lft asc",limit_page_length=0)
    by_name={x.name:x for x in lines};children={}
    for x in lines:children.setdefault(x.parent_budget_line,[]).append(x.name)
    for values in children.values():values.sort(key=_sort_key)
    data_scope,included=_budget_line_scopes(lines,project,filters.get("budget_lines"))
    roots=sorted([x for x in included if not by_name[x].parent_budget_line or by_name[x].parent_budget_line not in included],key=_sort_key)
    ordered=[];stack=list(reversed(roots))
    while stack:
      name=stack.pop()
      if name in ordered:continue
      ordered.append(name)
      stack.extend(reversed([x for x in children.get(name,[]) if x in included]))
    if not ordered:return columns,[],_("No Budget Lines match the selected filters."),None,[]
    args={"company":company,"from_date":from_date,"to_date":to_date,"budget_lines":tuple(data_scope)}
    eligible_clause="AND acc.root_type='Expense'"
    scope_clause=""
    selected_accounts=_normalize_multiselect(filters.get("accounts"))
    if selected_accounts:
      selected_rows=frappe.db.sql("select name,lft,rgt from `tabAccount` where company=%(company)s and name in %(names)s",{"company":company,"names":tuple(selected_accounts)},as_dict=True)
      leaf_accounts=set()
      for selected in selected_rows:
        descendants=frappe.db.sql("select name from `tabAccount` where company=%(company)s and lft>=%(lft)s and rgt<=%(rgt)s and is_group=0 and disabled=0",{"company":company,"lft":selected.lft,"rgt":selected.rgt},as_dict=True)
        leaf_accounts.update(row.name for row in descendants)
      if not leaf_accounts:
        return columns,[],_("The selected accounts do not contain enabled ledger accounts for the selected company."),None,[]
      args["filtered_accounts"]=tuple(leaf_accounts)
      scope_clause=" AND gle.account IN %(filtered_accounts)s"
    include_assets=int(filters.get("include_asset_expenses") or 0)
    selected_assets=_normalize_multiselect(filters.get("asset_accounts"))
    if include_assets and not selected_assets:
      frappe.throw(_("Select at least one Asset Account Group / Account when Include Selected Asset Accounts is enabled."))
    if include_assets:
      asset_rows=frappe.db.sql("""select leaf.name from `tabAccount` root join `tabAccount` leaf on leaf.lft>=root.lft and leaf.rgt<=root.rgt where root.name in %(roots)s and root.company=%(company)s and leaf.is_group=0 and leaf.disabled=0 and leaf.root_type='Asset'""",{"roots":tuple(selected_assets),"company":company},as_dict=True)
      asset_names=tuple(x.name for x in asset_rows)
      if not asset_names:
        frappe.throw(_("The selected Asset accounts do not contain enabled non-group Asset ledger accounts for the selected company."))
      args["assets"]=asset_names
      eligible_clause="AND (acc.root_type='Expense' OR gle.account IN %(assets)s)"
    actuals=frappe.db.sql("""select gle.budget_line,gle.account,acc.root_type,sum(gle.debit-gle.credit) actual_amount from `tabGL Entry` gle join `tabAccount` acc on acc.name=gle.account where gle.docstatus=1 and gle.is_cancelled=0 and gle.company=%(company)s and gle.posting_date between %(from_date)s and %(to_date)s and gle.budget_line in %(budget_lines)s """+eligible_clause+scope_clause+" group by gle.budget_line,gle.account,acc.root_type",args,as_dict=True)
    actual_by_line={};accounts_by_line={}
    for x in actuals:
      actual_by_line[x.budget_line]=flt(actual_by_line.get(x.budget_line))+flt(x.actual_amount);accounts_by_line.setdefault(x.budget_line,[]).append(x)
    budget={n:(flt(by_name[n].line_cost) if n in data_scope else 0) for n in ordered}
    actual={n:(flt(actual_by_line.get(n)) if n in data_scope else 0) for n in ordered}
    for n in reversed(ordered):
      visible_children=[c for c in children.get(n,[]) if c in included]
      if visible_children:
       budget[n]=sum(budget.get(c,0) for c in visible_children)
       actual[n]=sum(actual.get(c,0) for c in visible_children)
    threshold=flt(filters.get("under_utilized_threshold") or 70);rows=[]
    for n in ordered:
      b=budget[n];a=actual[n];variance=b-a;util=a*100/b if b else 0
      status="Unbudgeted Expense" if not b and a else ("Over Budget" if variance<0 else ("Fully Utilized" if util>=100 else ("Under Utilized" if util<threshold else "Within Budget")))
      accs=accounts_by_line.get(n,[]);account=accs[0].account if len(accs)==1 else None
      rows.append({"budget_line":n,"account":account,"budget_amount":b,"actual_amount":a,"variance":variance,"utilization_percentage":util,"performance_status":status,"currency":currency,"parent":by_name[n].parent_budget_line if by_name[n].parent_budget_line in included else None,"is_account_row":0,"is_summary_row":int(by_name[n].is_group or len(accs)>1)})
      if show_account_details and not by_name[n].is_group and len(accs)>1:
       for x in sorted(accs,key=lambda z:z.account):rows.append({"budget_line":n+"::"+x.account,"account":x.account,"actual_amount":flt(x.actual_amount),"currency":currency,"parent":n,"is_account_row":1,"performance_status":_("Selected Asset Account") if x.root_type=="Asset" else _("Expense Account")})
    if int(filters.get("over_budget_only") or 0) or int(filters.get("under_utilized_only") or 0):
      row_map={x.get("budget_line"):x for x in rows if not x.get("is_account_row")}
      keep=set()
      for row in rows:
        if row.get("is_account_row"):continue
        status=row.get("performance_status")
        matched=(int(filters.get("over_budget_only") or 0) and status in ("Over Budget","Unbudgeted Expense")) or (int(filters.get("under_utilized_only") or 0) and status=="Under Utilized")
        if matched:
          current=row.get("budget_line");seen=set()
          while current and current not in seen:
            seen.add(current);keep.add(current);current=(row_map.get(current) or {}).get("parent")
      rows=[x for x in rows if x.get("budget_line") in keep or (x.get("is_account_row") and x.get("parent") in keep)]
    roots_data=[x for x in rows if not x.get("parent") and not x.get("is_account_row")];tb=sum(flt(x.get("budget_amount")) for x in roots_data);ta=sum(flt(x.get("actual_amount")) for x in roots_data);rate=ta*100/tb if tb else 0
    summary=[{"value":tb,"indicator":"Blue","label":_("Approved Budget"),"datatype":"Currency","currency":currency},{"value":ta,"indicator":"Blue","label":_("Total Actual"),"datatype":"Currency","currency":currency},{"value":tb-ta,"indicator":"Red" if ta>tb else "Green","label":_("Available Balance"),"datatype":"Currency","currency":currency},{"value":rate,"indicator":"Red" if rate>100 else "Green","label":_("Utilization Rate"),"datatype":"Percent"}]
    counts={}
    for x in rows:
      if not x.get("is_account_row"):counts[x.get("performance_status")]=counts.get(x.get("performance_status"),0)+1
    chart={"data":{"labels":list(counts),"datasets":[{"name":_("Budget Lines"),"values":list(counts.values())}]},"type":"donut","height":300}
    return finalize_report_result((columns, rows, "", chart, summary, 1))


def execute_period_commitment(filters=None):
    filters=frappe._dict(filters or {})
    company=filters.get("company")
    if not company:return [],[],_("Select a Company."),None,[]
    period_name=filters.get("budget_period")
    if not period_name: return [],[],_("Select a Budget Period for Period & Commitments view."),None,[]
    period=frappe.get_doc("Budget Period",period_name)
    if period.company!=company: frappe.throw(_("Budget Period does not belong to Company."))
    currency=frappe.db.get_value("Company",company,"default_currency")
    conditions=["p.company=%s"];values=[company]
    project=filters.get("project")
    if project:conditions.append("bl.project=%s");values.append(project)
    lines=frappe.db.sql("select bl.name,bl.name1,bl.parent_budget_line,bl.is_group,bl.project,bl.lft,bl.rgt from `tabBudget Line` bl inner join `tabProject` p on p.name=bl.project where "+" and ".join(conditions)+" order by bl.lft",values,as_dict=True)
    data_scope,display_scope=_budget_line_scopes(lines,project,filters.get("budget_lines"))
    all_by_name={x.name:x for x in lines}
    lines=[x for x in lines if x.name in display_scope]
    names=[x.name for x in lines]
    if not names:return [],[],_("No Budget Lines match the selected filters."),None,[]
    allocations={x.parent:flt(x.amount) for x in frappe.db.sql("select parent,sum(allocated_amount) amount from `tabBudget Period Allocation` where budget_period=%s and parent in %s group by parent",(period.name,tuple(data_scope)),as_dict=True)}
    from qorg.qorg.finance_period_control.actuals import actual_for_line
    actuals={x.name:actual_for_line(company,x.name,period.from_date,period.to_date) for x in lines if x.name in data_scope and not x.is_group}
    from qorg.qorg.finance_period_control.period_balances import period_balances
    commitments={x.budget_line:flt(x.amount) for x in period_balances(company,period.name,list(data_scope),filters.get("project"))}
    by={x.name:x for x in lines};children={}
    for x in lines:children.setdefault(x.parent_budget_line,[]).append(x.name)
    budget={n:(allocations.get(n,0) if n in data_scope else 0) for n in names}
    actual={n:(actuals.get(n,0) if n in data_scope else 0) for n in names}
    commit={n:(commitments.get(n,0) if n in data_scope else 0) for n in names}
    for n in reversed(names):
        cs=[c for c in children.get(n,[]) if c in display_scope]
        if cs:
            budget[n]=sum(budget.get(c,0) for c in cs)
            actual[n]=sum(actual.get(c,0) for c in cs)
            commit[n]=sum(commit.get(c,0) for c in cs)
    rows=[]
    for n in names:
        b,a,c=budget[n],actual[n],commit[n];used=a+c;available=b-used;util=(used/b*100) if b else 0
        status="Over Budget" if available<0 else "Warning" if util>=90 else "Healthy" if b else "Review Required"
        rows.append({"budget_line":n,"budget_line__title":by[n].name1,"parent":by[n].parent_budget_line if by[n].parent_budget_line in names else None,"project":by[n].project,"is_group":by[n].is_group,"budget_period":period.name,"budget_amount":b,"actual_amount":a,"commitment_amount":c,"obligated_amount":used,"available_amount":available,"utilization_percentage":util,"performance_status":status,"currency":currency})
    columns=[{"label":_("Budget Line"),"fieldname":"budget_line","fieldtype":"Link","options":"Budget Line","width":300,"sticky":True},{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":180,"sticky":True},{"label":_("Period Budget"),"fieldname":"budget_amount","fieldtype":"Currency","options":"currency","width":125},{"label":_("Actual Expense"),"fieldname":"actual_amount","fieldtype":"Currency","options":"currency","width":125},{"label":_("Open Commitment"),"fieldname":"commitment_amount","fieldtype":"Currency","options":"currency","width":135},{"label":_("Actual + Commitment"),"fieldname":"obligated_amount","fieldtype":"Currency","options":"currency","width":150},{"label":_("Available"),"fieldname":"available_amount","fieldtype":"Currency","options":"currency","width":125},{"label":_("Utilization %"),"fieldname":"utilization_percentage","fieldtype":"Percent","width":110},{"label":_("Status"),"fieldname":"performance_status","width":130}]
    roots=[x for x in rows if not x.get("parent")]
    leaves=[x for x in rows if not x["is_group"]]
    summary=[{"value":sum(x["budget_amount"] for x in roots),"label":_("Period Budget"),"datatype":"Currency","currency":currency},{"value":sum(x["actual_amount"] for x in roots),"label":_("Actual"),"datatype":"Currency","currency":currency},{"value":sum(x["commitment_amount"] for x in roots),"label":_("Commitments"),"datatype":"Currency","currency":currency},{"value":sum(x["available_amount"] for x in roots),"label":_("Available"),"datatype":"Currency","currency":currency}]
    chart={"data":{"labels":[x["budget_line__title"] or x["budget_line"] for x in leaves[:25]],"datasets":[{"name":_("Budget"),"values":[x["budget_amount"] for x in leaves[:25]]},{"name":_("Actual"),"values":[x["actual_amount"] for x in leaves[:25]]},{"name":_("Commitment"),"values":[x["commitment_amount"] for x in leaves[:25]]}]},"type":"bar"}
    return finalize_report_result(columns,rows,None,chart,summary)

def execute(filters=None):
    filters=frappe._dict(filters or {})
    if filters.get("view_mode")=="Period & Commitments": return execute_period_commitment(filters)
    return execute_legacy(filters)
