from __future__ import annotations
from qorg.qorg.project_management.report_link_titles import finalize_report_result
import re
import frappe
from qorg.qorg.enterprise_foundation.report_security import require_company, readable_names, append_parent_scope
from frappe import _
from frappe.utils import flt, nowdate
from qorg.qorg.finance_period_control.account_policy import account_selection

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

def _in_clause(field, values, params):
    if not values:return None
    params.extend(values)
    return f"{field} in ({', '.join(['%s'] * len(values))})"

def _policy_actual_rows(company,budget_line,from_date,to_date,basis,allowed_accounts=None):
    selection=account_selection(company,to_date,basis or "Expense Only")
    params=[company,budget_line,from_date,to_date];conditions=[]
    included=_in_clause("gl.account",selection["included"],params)
    excluded=_in_clause("gl.account",selection["excluded"],params)
    if not selection["enabled"]:conditions.append(f"({selection['basis_clause']})")
    elif selection["mode"]=="Replace Recognition Basis":
        if not included:return []
        conditions.append(f"({included})")
    else:conditions.append(f"(({selection['basis_clause']})"+(f" or ({included})" if included else "")+")")
    if excluded:conditions.append(f"not ({excluded})")
    allowed=_in_clause("gl.account",allowed_accounts or [],params)
    if allowed:conditions.append(f"({allowed})")
    sql="""select gl.account,a.root_type,sum(gl.debit-gl.credit) actual_amount
    from `tabGL Entry` gl inner join `tabAccount` a on a.name=gl.account
    where gl.is_cancelled=0 and gl.docstatus=1 and gl.company=%s and gl.budget_line=%s
    and gl.posting_date between %s and %s and """+" and ".join(conditions)+" group by gl.account,a.root_type"
    return frappe.db.sql(sql,tuple(params),as_dict=True)

def _under_utilized_threshold(filters):
    threshold=flt(filters.get("under_utilized_threshold") if filters.get("under_utilized_threshold") is not None else 70)
    if threshold<0 or threshold>100:
        frappe.throw(_("Under-Utilized Below % must be between 0 and 100."))
    return threshold

def _tree_depth(row_name, row_by_name, visible_names):
    depth=0
    current=row_name
    visited=set()
    while current and current not in visited:
        visited.add(current)
        row=row_by_name.get(current)
        parent=row.parent_budget_line if row else None
        if not parent or parent not in visible_names:
            break
        depth+=1
        current=parent
    return depth


def _limit_tree_rows(rows, filters):
    level=filters.get("tree_level")
    if level in (None, "", "All"):
        return rows
    try:
        max_depth=max(int(level)-1,0)
    except (TypeError,ValueError):
        return rows
    return [row for row in rows if int(row.get("indent") or 0)<=max_depth]

def execute_legacy(filters=None):
    filters=frappe._dict(filters or {})
    company=filters.get("company"); project=filters.get("project")
    from_date=filters.get("from_date") or "1900-01-01"; to_date=filters.get("to_date") or nowdate()
    if not company:return [],[],_("Select a Company."),None,[]
    require_company(company)
    if from_date>to_date:frappe.throw(_("From Date cannot be later than To Date."))
    currency=frappe.db.get_value("Company",company,"default_currency")
    show_account_column=int(filters.get("show_account_column") or 0)
    show_account_details=int(filters.get("show_account_details") if filters.get("show_account_details") is not None else 1)
    if not show_account_column:show_account_details=0
    columns=[{"label":_("Budget Line Code"),"fieldname":"budget_line_node","fieldtype":"Data","width":180,"sticky":True},{"label":_("Budget Line Name"),"fieldname":"budget_line","fieldtype":"Link","options":"Budget Line","width":330 if show_account_column else 480,"sticky":True}]
    if show_account_column:columns.append({"label":_("Account"),"fieldname":"account","fieldtype":"Link","options":"Account","width":270})
    columns.extend([
      {"label":_("Budget Amount"),"fieldname":"budget_amount","fieldtype":"Currency","options":"currency","width":135},
      {"label":_("Actual Expense"),"fieldname":"actual_amount","fieldtype":"Currency","options":"currency","width":135},
      {"label":_("Available Balance"),"fieldname":"variance","fieldtype":"Currency","options":"currency","width":140},
      {"label":_("Utilization %"),"fieldname":"utilization_percentage","fieldtype":"Percent","width":110},
      {"label":_("Performance Status"),"fieldname":"performance_status","fieldtype":"Data","width":155},
    ])
    projects=readable_names("Project",{"company":company,**({"name":project} if project else {})})
    if not projects:return columns,[],_("No Budget Lines match the selected filters."),None,[]
    lines=frappe.get_list("Budget Line",filters={"project":["in",projects]},fields=["name","budget_line","name1","parent_budget_line","is_group","project","line_cost","recognition_basis","lft","rgt"],order_by="lft asc",limit_page_length=0)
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
    selected_accounts=_normalize_multiselect(filters.get("accounts"));allowed_accounts=None
    if selected_accounts:
      selected_rows=frappe.db.sql("select name,lft,rgt from `tabAccount` where company=%(company)s and name in %(names)s",{"company":company,"names":tuple(selected_accounts)},as_dict=True);allowed=set()
      for selected in selected_rows:
        allowed.update(x.name for x in frappe.db.sql("select name from `tabAccount` where company=%(company)s and lft>=%(lft)s and rgt<=%(rgt)s and is_group=0 and disabled=0",{"company":company,"lft":selected.lft,"rgt":selected.rgt},as_dict=True))
      if not allowed:return columns,[],_("The selected accounts do not contain enabled ledger accounts for the selected company."),None,[]
      allowed_accounts=sorted(allowed)
    actuals=[]
    for line_name in data_scope:
      line=by_name[line_name]
      if not line.is_group:
       for item in _policy_actual_rows(company,line_name,from_date,to_date,line.recognition_basis,allowed_accounts):item.budget_line=line_name;actuals.append(item)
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
    threshold=_under_utilized_threshold(filters);rows=[]
    for n in ordered:
      b=budget[n];a=actual[n];variance=b-a;util=a*100/b if b else 0
      status="Unbudgeted Expense" if not b and a else ("Over Budget" if variance<0 else ("Fully Utilized" if util>=100 else ("Under Utilized" if util<threshold else "Within Budget")))
      accs=accounts_by_line.get(n,[]);account=accs[0].account if len(accs)==1 else None
      indent=_tree_depth(n,by_name,included)
      has_children=any(child in included for child in children.get(n,[]))
      rows.append({"budget_line_node":n,"budget_line_code":by_name[n].budget_line or n,"budget_line":n,"budget_line__title":by_name[n].name1 or n,"account":account,"budget_amount":b,"actual_amount":a,"variance":variance,"utilization_percentage":util,"performance_status":status,"currency":currency,"parent":by_name[n].parent_budget_line if by_name[n].parent_budget_line in included else None,"is_account_row":0,"is_summary_row":int(by_name[n].is_group or len(accs)>1),"indent":indent,"has_children":int(has_children)})
      if show_account_details and not by_name[n].is_group and len(accs)>1:
       for x in sorted(accs,key=lambda z:z.account):rows.append({"budget_line_node":n+"::"+x.account,"budget_line_code":"","budget_line":n+"::"+x.account,"budget_line__title":"","account":x.account,"actual_amount":flt(x.actual_amount),"currency":currency,"parent":n,"is_account_row":1,"indent":indent+1,"has_children":0,"performance_status":_("Eligible Asset Account") if x.root_type=="Asset" else _("Eligible Expense Account")})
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
    summary=[{"value":tb,"indicator":"Blue","label":_("Approved Budget"),"datatype":"Currency","currency":currency},{"value":ta,"indicator":"Blue","label":_("Total Actual"),"datatype":"Currency","currency":currency},{"value":tb-ta,"indicator":"Red" if ta>tb else "Green","label":_("Available Balance"),"datatype":"Currency","currency":currency},{"value":rate,"indicator":"Red" if rate>100 else ("Orange" if rate<_under_utilized_threshold(filters) else "Green"),"label":_("Utilization Rate"),"datatype":"Percent"}]
    counts={}
    for x in rows:
      if not x.get("is_account_row"):counts[x.get("performance_status")]=counts.get(x.get("performance_status"),0)+1
    rows=_limit_tree_rows(rows,filters)
    return finalize_report_result((columns, rows, "", None, summary, 1))


def execute_period_commitment(filters=None):
    filters=frappe._dict(filters or {})
    company=filters.get("company")
    if not company:return [],[],_("Select a Company."),None,[]
    period_name=filters.get("budget_period")
    if not period_name: return [],[],_("Select a Budget Period for Period & Commitments view."),None,[]
    require_company(company)
    period=frappe.get_doc("Budget Period",period_name)
    period.check_permission("read")
    if period.company!=company: frappe.throw(_("Budget Period does not belong to Company."))
    currency=frappe.db.get_value("Company",company,"default_currency")
    conditions=["p.company=%s"];values=[company]
    project=filters.get("project")
    append_parent_scope(conditions,values,"Project","p",{"company":company,**({"name":project} if project else {})})
    append_parent_scope(conditions,values,"Budget Line","bl",{"project":project} if project else None)
    if project:conditions.append("bl.project=%s");values.append(project)
    lines=frappe.db.sql("select bl.name,bl.budget_line,bl.name1,bl.parent_budget_line,bl.is_group,bl.project,bl.recognition_basis,bl.lft,bl.rgt from `tabBudget Line` bl inner join `tabProject` p on p.name=bl.project where "+" and ".join(conditions)+" order by bl.lft",values,as_dict=True)
    data_scope,display_scope=_budget_line_scopes(lines,project,filters.get("budget_lines"))
    all_by_name={x.name:x for x in lines}
    lines=[x for x in lines if x.name in display_scope]
    names=[x.name for x in lines]
    if not names:return [],[],_("No Budget Lines match the selected filters."),None,[]
    allocations={x.parent:flt(x.amount) for x in frappe.db.sql("select parent,sum(allocated_amount) amount from `tabBudget Period Allocation` where budget_period=%s and parent in %s group by parent",(period.name,tuple(data_scope)),as_dict=True)}
    from qorg.qorg.finance_period_control.actuals import actual_for_line
    actuals={x.name:actual_for_line(company,x.name,period.from_date,period.to_date,x.recognition_basis) for x in lines if x.name in data_scope and not x.is_group}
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
        indent=_tree_depth(n,by,display_scope)
        has_children=any(child in display_scope for child in children.get(n,[]))
        b,a,c=budget[n],actual[n],commit[n];used=a+c;available=b-used;util=(used/b*100) if b else 0
        status="Over Budget" if available<0 else "Warning" if util>=90 else "Healthy" if b else "Review Required"
        rows.append({"budget_line_node":n,"budget_line_code":by[n].budget_line or n,"budget_line":n,"budget_line__title":by[n].name1 or n,"parent":by[n].parent_budget_line if by[n].parent_budget_line in names else None,"project":by[n].project,"is_group":by[n].is_group,"budget_period":period.name,"budget_amount":b,"actual_amount":a,"commitment_amount":c,"obligated_amount":used,"available_amount":available,"utilization_percentage":util,"performance_status":status,"currency":currency,"indent":indent,"has_children":int(has_children)})
    columns=[{"label":_("Budget Line Code"),"fieldname":"budget_line_node","fieldtype":"Data","width":180,"sticky":True},{"label":_("Budget Line Name"),"fieldname":"budget_line","fieldtype":"Link","options":"Budget Line","width":300,"sticky":True},{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":180},{"label":_("Period Budget"),"fieldname":"budget_amount","fieldtype":"Currency","options":"currency","width":125},{"label":_("Actual Expense"),"fieldname":"actual_amount","fieldtype":"Currency","options":"currency","width":125},{"label":_("Open Commitment"),"fieldname":"commitment_amount","fieldtype":"Currency","options":"currency","width":135},{"label":_("Actual + Commitment"),"fieldname":"obligated_amount","fieldtype":"Currency","options":"currency","width":150},{"label":_("Available"),"fieldname":"available_amount","fieldtype":"Currency","options":"currency","width":125},{"label":_("Utilization %"),"fieldname":"utilization_percentage","fieldtype":"Percent","width":110},{"label":_("Status"),"fieldname":"performance_status","width":130}]
    roots=[x for x in rows if not x.get("parent")]
    leaves=[x for x in rows if not x["is_group"]]
    summary=[{"value":sum(x["budget_amount"] for x in roots),"indicator":"Blue","label":_("Period Budget"),"datatype":"Currency","currency":currency},{"value":sum(x["actual_amount"] for x in roots),"indicator":"Blue","label":_("Actual"),"datatype":"Currency","currency":currency},{"value":sum(x["commitment_amount"] for x in roots),"indicator":"Orange","label":_("Commitments"),"datatype":"Currency","currency":currency},{"value":sum(x["available_amount"] for x in roots),"indicator":"Red" if sum(x["available_amount"] for x in roots)<0 else "Green","label":_("Available"),"datatype":"Currency","currency":currency}]
    rows=_limit_tree_rows(rows,filters)
    return finalize_report_result(columns,rows,None,None,summary)

def execute(filters=None):
    filters=frappe._dict(filters or {})
    if filters.get("view_mode")=="Period & Commitments": return execute_period_commitment(filters)
    return execute_legacy(filters)
