"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Project Closure Readiness and Assurance v1.1 VERIFIED PROJECT INTEGRATION
    filters = filters or {}
    view = filters.get("view") or "Executive Closure Readiness"
    today = frappe.utils.nowdate()
    include_closed = int(filters.get("include_closed_projects") or 0)

    selected={}
    for key in ["projects","project_managers","stages","donors","partners","closure_statuses","overall_readiness","closure_domains","checklist_statuses","action_statuses","action_owners","departments","priorities"]:
        raw=filters.get(key); vals=[]
        if isinstance(raw,list):
            for item in raw:
                val=item.get("value") if isinstance(item,dict) else item
                if val and str(val) not in vals: vals.append(str(val))
        elif raw:
            for item in str(raw).split(","):
                val=item.strip()
                if val and val not in vals: vals.append(val)
        selected[key]=vals

    # Safe physical-field discovery.
    pmeta=frappe.get_meta("Project"); clmeta=frappe.get_meta("Project Closure")
    layout_types=["Table","Table MultiSelect","Section Break","Column Break","Tab Break","HTML","Button","Heading","Fold"]
    pfields=["name","project_name","status","company"]
    for f in ["custom_project_stage","custom_project_manager","custom_calculated_project_health","custom_project_health","custom_implementation_status","custom_funding_status","custom_project_currency","custom_current_implementation_budget","custom_beneficiary_tracking_required","custom_beneficiary_plan_status","custom_beneficiary_actuals_finalized","custom_activities_progress_percentage","custom_indicators_achievement_percentage","custom_individual_achievement","custom_household_achievement","custom_total_activities","custom_completed_activities","custom_in_progress_activities","custom_delayed_activities","custom_not_started_activities","custom_on_hold_activities","custom_at_risk_activities","custom_critical_activities","custom_total_indicators","custom_assessed_indicators","custom_not_assessed_indicators","custom_critical_indicators","percent_complete","expected_start_date","expected_end_date","actual_start_date","actual_end_date"]:
        if pmeta.has_field(f):
            fd=pmeta.get_field(f)
            if fd and fd.fieldtype not in layout_types and int(fd.is_virtual or 0)==0: pfields.append(f)
    pfilters={}
    if selected.get("projects"): pfilters["name"]=["in",selected.get("projects")]
    projects=frappe.get_list("Project",filters=pfilters,fields=pfields,limit_page_length=0)
    pmap={}; pnames=[]
    for p in projects:
        pn=p.get("name") or ""; stage=p.get("custom_project_stage") or p.get("status") or ""
        if not include_closed and stage in ["Closed","Cancelled","Rejected"]: continue
        if selected.get("project_managers") and (p.get("custom_project_manager") or "") not in selected.get("project_managers"): continue
        if selected.get("stages") and stage not in selected.get("stages"): continue
        pmap[pn]=p; pnames.append(pn)

    donors={}; partners={}
    if pnames and frappe.db.exists("DocType","Project Funding Source"):
        m=frappe.get_meta("Project Funding Source"); fs=["parent"]
        if m.has_field("donor"): fs.append("donor")
        for r in frappe.get_all("Project Funding Source",filters={"parent":["in",pnames],"parenttype":"Project"},fields=fs,limit_page_length=0):
            pn=r.get("parent") or ""; val=r.get("donor") or ""
            if pn not in donors: donors[pn]=[]
            if val and val not in donors[pn]: donors[pn].append(val)
    if pnames and frappe.db.exists("DocType","Project Partner"):
        m=frappe.get_meta("Project Partner"); fs=["parent"]
        for f in ["partner","implementation_partner"]:
            if m.has_field(f): fs.append(f)
        for r in frappe.get_all("Project Partner",filters={"parent":["in",pnames],"parenttype":"Project"},fields=fs,limit_page_length=0):
            pn=r.get("parent") or ""; val=r.get("partner") or r.get("implementation_partner") or ""
            if pn not in partners: partners[pn]=[]
            if val and val not in partners[pn]: partners[pn].append(val)
    kept=[]
    for pn in pnames:
        ok=True
        if selected.get("donors"):
            ok=False
            for x in donors.get(pn,[]):
                if x in selected.get("donors"): ok=True
        if ok and selected.get("partners"):
            ok=False
            for x in partners.get(pn,[]):
                if x in selected.get("partners"): ok=True
        if ok: kept.append(pn)
    pnames=kept

    # Closure records, only physical columns.
    possible=["name","project","docstatus","creation","modified","closure_code","closure_title","status","workflow_state","closure_status","overall_closure_status","planned_closure_date","actual_closure_date","closure_date","prepared_by","prepared_on","reviewed_by","reviewed_on","approved_by","approved_on","approval_date","technical_status","programme_status","financial_status","procurement_status","asset_status","assets_status","hr_status","human_resources_status","partner_status","compliance_status","sustainability_status","handover_status","final_narrative_report_status","final_financial_report_status","audit_status","refund_status","balance_status","lessons_learned","key_achievements","challenges","recommendations","management_response","closure_summary","final_evaluation_status","monitoring_status","monitoring_days","monitoring_message","checklist_items","outstanding_actions"]
    cf=[]
    for f in possible:
        if f in ["name","docstatus","creation","modified"]: cf.append(f)
        elif clmeta.has_field(f):
            fd=clmeta.get_field(f)
            if fd and fd.fieldtype not in layout_types and int(fd.is_virtual or 0)==0: cf.append(f)
    clfilters={"docstatus":["<",2]}
    # An empty permitted/filtered project set never broadens the report.
    clfilters["project"]=["in",pnames]
    closures=frappe.get_list("Project Closure",filters=clfilters,fields=cf,order_by="modified desc",limit_page_length=0) if pnames else []
    closure_by_project={}; closure_names=[]
    for c in closures:
        pn=c.get("project") or ""
        if pn and pn not in closure_by_project: closure_by_project[pn]=c
        closure_names.append(c.get("name"))

    # Discover checklist and action tables from parent Meta first, then known DocTypes.
    check_dt=""; action_dt=""
    for df in clmeta.fields:
        if df.fieldtype=="Table" and df.options:
            text=(str(df.fieldname or "")+" "+str(df.label or "")+" "+str(df.options or "")).lower()
            if "checklist" in text: check_dt=df.options
            if "outstanding" in text or "action" in text: action_dt=df.options
    if not check_dt and frappe.db.exists("DocType","Closure Checklist Item"): check_dt="Closure Checklist Item"
    if not action_dt and frappe.db.exists("DocType","Closure Outstanding Action"): action_dt="Closure Outstanding Action"
    check_map={}; action_map={}
    if check_dt and closure_names:
        m=frappe.get_meta(check_dt); fs=["name","parent","idx"]
        for f in ["closure_domain","item_code","requirement","mandatory","status","item_status","completion_date","evidence","justification","responsible_employee","responsible_department","notes"]:
            if m.has_field(f):
                fd=m.get_field(f)
                if fd and fd.fieldtype not in layout_types and int(fd.is_virtual or 0)==0: fs.append(f)
        for r in frappe.get_all(check_dt,filters={"parent":["in",closure_names],"parenttype":"Project Closure"},fields=fs,order_by="parent asc, idx asc",limit_page_length=0):
            pn=r.get("parent") or ""
            if pn not in check_map: check_map[pn]=[]
            check_map[pn].append(r)
    if action_dt and closure_names:
        m=frappe.get_meta(action_dt); fs=["name","parent","idx"]
        for f in ["action_title","action_description","closure_domain","priority","status","action_status","responsible_employee","action_owner","responsible_department","due_date","completion_date","evidence","notes","monitoring_status","monitoring_days","monitoring_message"]:
            if m.has_field(f):
                fd=m.get_field(f)
                if fd and fd.fieldtype not in layout_types and int(fd.is_virtual or 0)==0: fs.append(f)
        for r in frappe.get_all(action_dt,filters={"parent":["in",closure_names],"parenttype":"Project Closure"},fields=fs,order_by="parent asc, idx asc",limit_page_length=0):
            pn=r.get("parent") or ""
            if pn not in action_map: action_map[pn]=[]
            action_map[pn].append(r)

    # Supporting open-record counts.
    default_open={}
    for pn in pnames: default_open[pn]={"risks":0,"issues":0,"deliverables":0,"changes":0}
    if pnames and frappe.db.exists("DocType","Project Risk"):
        for r in frappe.get_list("Project Risk",filters={"project":["in",pnames],"status":["not in",["Closed","Inactive","Cancelled"]]},fields=["project"],limit_page_length=0):
            pn=r.get("project") or ""
            if pn in default_open: default_open[pn]["risks"]=default_open[pn].get("risks",0)+1
    if pnames and frappe.db.exists("DocType","Issue"):
        for r in frappe.get_list("Issue",filters={"project":["in",pnames],"status":["not in",["Resolved","Closed","Cancelled"]]},fields=["project"],limit_page_length=0):
            pn=r.get("project") or ""
            if pn in default_open: default_open[pn]["issues"]=default_open[pn].get("issues",0)+1
    if pnames and frappe.db.exists("DocType","Project Compliance Deliverable"):
        dm=frappe.get_meta("Project Compliance Deliverable"); sf="status"
        for r in frappe.get_list("Project Compliance Deliverable",filters={"project":["in",pnames],sf:["not in",["Approved","Waived","Rejected","Cancelled"]],"docstatus":["<",2]},fields=["project"],limit_page_length=0):
            pn=r.get("project") or ""
            if pn in default_open: default_open[pn]["deliverables"]=default_open[pn].get("deliverables",0)+1
    if pnames and frappe.db.exists("DocType","Project Change Request"):
        cm=frappe.get_meta("Project Change Request"); sf="status"
        for r in frappe.get_list("Project Change Request",filters={"project":["in",pnames],sf:["not in",["Rejected","Cancelled","Implemented","Verified","Completed"]],"docstatus":["<",2]},fields=["project"],limit_page_length=0):
            pn=r.get("project") or ""
            if pn in default_open: default_open[pn]["changes"]=default_open[pn].get("changes",0)+1

    rows=[]; check_rows=[]; action_rows=[]
    for pn in pnames:
        p=pmap.get(pn); c=closure_by_project.get(pn); cname=c.get("name") if c else ""; checks=check_map.get(cname,[]) if cname else []; actions=action_map.get(cname,[]) if cname else []
        total=len(checks); mandatory=0; complete=0; mandatory_pending=0; evidence_missing=0; domains=[]; checklist_states=[]
        for x in checks:
            domain=x.get("closure_domain") or "Unclassified"; st=x.get("status") or x.get("item_status") or "Not Assessed"; is_mand=int(x.get("mandatory") or 0)==1
            if domain not in domains: domains.append(domain)
            if st not in checklist_states: checklist_states.append(st)
            if is_mand: mandatory=mandatory+1
            if st in ["Complete","Completed","Compliant","Not Applicable"]: complete=complete+1
            elif is_mand: mandatory_pending=mandatory_pending+1
            if st in ["Complete","Completed"] and not x.get("evidence"): evidence_missing=evidence_missing+1
            cr={"project":pn,"closure":cname,"domain":domain,"item_code":x.get("item_code") or "","requirement":x.get("requirement") or "","mandatory":1 if is_mand else 0,"item_status":st,"completion_date":x.get("completion_date"),"evidence":x.get("evidence") or "","justification":x.get("justification") or "","responsible_employee":x.get("responsible_employee") or "","responsible_department":x.get("responsible_department") or "","notes":x.get("notes") or ""}
            check_rows.append(cr)
        open_actions=0; overdue_actions=0; critical_actions=0; action_states=[]; action_owners=[]; action_departments=[]; priorities=[]
        for a in actions:
            st=a.get("status") or a.get("action_status") or "Open"; priority=a.get("priority") or ""; owner=a.get("responsible_employee") or a.get("action_owner") or ""; dept=a.get("responsible_department") or ""; due=a.get("due_date"); completed=st in ["Completed","Closed","Cancelled"]
            overdue=False
            if due and not completed and str(due)<str(today): overdue=True
            if not completed: open_actions=open_actions+1
            if overdue: overdue_actions=overdue_actions+1
            if priority in ["Critical","Urgent"] and not completed: critical_actions=critical_actions+1
            for val,arr in [(st,action_states),(owner,action_owners),(dept,action_departments),(priority,priorities)]:
                if val and val not in arr: arr.append(val)
            action_rows.append({"project":pn,"closure":cname,"action":a.get("name"),"domain":a.get("closure_domain") or "","action_title":a.get("action_title") or a.get("action_description") or a.get("name"),"priority":priority,"action_status":st,"action_owner":owner,"department":dept,"due_date":due,"completion_date":a.get("completion_date"),"overdue_flag":1 if overdue else 0,"evidence":a.get("evidence") or "","notes":a.get("notes") or "","monitoring_status":a.get("monitoring_status") or ""})
        checklist_pct=round(float(complete)*100.0/float(total),2) if total else 0.0
        overall=(c.get("overall_closure_status") if c else "") or "Not Assessed"; closure_state=((c.get("status") or c.get("closure_status")) if c else "") or "Not Started"
        openvals=default_open.get(pn,{})
        blockers=mandatory_pending+overdue_actions+critical_actions+openvals.get("risks",0)+openvals.get("issues",0)+openvals.get("deliverables",0)+openvals.get("changes",0)
        quality=[]
        if not c: quality.append("No Closure Record")
        if overall=="Ready for Closure" and mandatory_pending>0: quality.append("Ready with Mandatory Checklist Pending")
        if overall=="Ready for Closure" and (critical_actions>0 or overdue_actions>0): quality.append("Ready with Open Critical or Overdue Actions")
        if overall=="Ready for Closure" and (openvals.get("risks",0)>0 or openvals.get("issues",0)>0): quality.append("Ready with Open Risks or Issues")
        if overall=="Ready for Closure" and openvals.get("deliverables",0)>0: quality.append("Ready with Pending Deliverables")
        if overall=="Ready for Closure" and openvals.get("changes",0)>0: quality.append("Ready with Pending Change Requests")
        if evidence_missing>0: quality.append("Completed Checklist Items Without Evidence")
        if overall=="Ready for Closure" and float(p.get("custom_activities_progress_percentage") or 0)<100: quality.append("Activities Progress Below 100%")
        if overall=="Ready for Closure" and int(p.get("custom_delayed_activities") or 0)>0: quality.append("Delayed Activities Remain")
        if overall=="Ready for Closure" and int(p.get("custom_critical_activities") or 0)>0: quality.append("Critical Activities Remain")
        if overall=="Ready for Closure" and int(p.get("custom_not_assessed_indicators") or 0)>0: quality.append("Indicators Not Assessed")
        if overall=="Ready for Closure" and int(p.get("custom_critical_indicators") or 0)>0: quality.append("Critical Indicators Remain")
        if overall=="Ready for Closure" and int(p.get("custom_beneficiary_tracking_required") or 0)==1 and int(p.get("custom_beneficiary_actuals_finalized") or 0)!=1: quality.append("Beneficiary Actuals Not Finalized")
        if c and closure_state in ["Approved","Closed"] and not (c.get("approved_on") or c.get("approval_date")): quality.append("Approved Closure Without Approval Date")
        financial=(c.get("financial_status") or c.get("final_financial_report_status") or "Not Assessed") if c else "Not Assessed"
        partner=(c.get("partner_status") or "Not Assessed") if c else "Not Assessed"
        compliance=(c.get("compliance_status") or "Not Assessed") if c else "Not Assessed"
        sustainability=(c.get("sustainability_status") or c.get("handover_status") or "Not Assessed") if c else "Not Assessed"
        if overall=="Ready for Closure" and financial not in ["Complete","Completed","Not Applicable"]: quality.append("Financial Closeout Incomplete")
        if overall=="Ready for Closure" and partner not in ["Complete","Completed","Not Applicable"]: quality.append("Partner Closeout Incomplete")
        if overall=="Ready for Closure" and compliance not in ["Complete","Completed","Not Applicable"]: quality.append("Compliance and Records Incomplete")
        if overall=="Ready for Closure" and sustainability not in ["Complete","Completed","Not Applicable"]: quality.append("Sustainability and Handover Incomplete")
        score=0; attention="No Immediate Issue"
        if critical_actions>0 or (overall=="Ready for Closure" and blockers>0): score=100; attention="Critical Attention"
        elif overdue_actions>0 or mandatory_pending>0 or overall=="Not Ready": score=80; attention="Review Required"
        elif quality or overall in ["Not Assessed","Ready with Outstanding Actions"]: score=60; attention="Monitor"
        row={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","donors":", ".join(donors.get(pn,[])),"partners":", ".join(partners.get(pn,[])),"planned_end_date":p.get("expected_end_date"),"implementation_status":p.get("custom_implementation_status") or "","project_health":p.get("custom_calculated_project_health") or p.get("custom_project_health") or "Not Assessed","overall_progress":float(p.get("percent_complete") or 0),"activities_progress":float(p.get("custom_activities_progress_percentage") or 0),"indicators_achievement":float(p.get("custom_indicators_achievement_percentage") or 0),"beneficiary_plan_status":p.get("custom_beneficiary_plan_status") or "","beneficiary_actuals_finalized":int(p.get("custom_beneficiary_actuals_finalized") or 0),"project_currency":p.get("custom_project_currency") or "","current_implementation_budget":float(p.get("custom_current_implementation_budget") or 0),"total_activities":int(p.get("custom_total_activities") or 0),"completed_activities":int(p.get("custom_completed_activities") or 0),"delayed_activities":int(p.get("custom_delayed_activities") or 0),"critical_activities":int(p.get("custom_critical_activities") or 0),"total_indicators":int(p.get("custom_total_indicators") or 0),"not_assessed_indicators":int(p.get("custom_not_assessed_indicators") or 0),"critical_indicators":int(p.get("custom_critical_indicators") or 0),"closure":cname,"closure_status":closure_state,"overall_closure_status":overall,"planned_closure_date":c.get("planned_closure_date") if c else None,"actual_closure_date":(c.get("actual_closure_date") or c.get("closure_date")) if c else None,"checklist_total":total,"checklist_complete":complete,"checklist_completion":checklist_pct,"mandatory_pending":mandatory_pending,"outstanding_actions":open_actions,"overdue_actions":overdue_actions,"critical_actions":critical_actions,"open_risks":openvals.get("risks",0),"open_issues":openvals.get("issues",0),"pending_deliverables":openvals.get("deliverables",0),"pending_changes":openvals.get("changes",0),"financial_status":financial,"partner_status":partner,"compliance_status":compliance,"sustainability_status":sustainability,"closure_blockers":blockers,"quality_issue_count":len(quality),"quality_flags":"; ".join(quality),"attention_score":score,"management_attention":attention,"_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":", ".join(donors.get(pn,[])),"_context_partners":", ".join(partners.get(pn,[])),"_context_closure_statuses":closure_state,"_context_overall_readiness":overall,"_context_closure_domains":", ".join(domains),"_context_checklist_statuses":", ".join(checklist_states),"_context_action_statuses":", ".join(action_states),"_context_action_owners":", ".join(action_owners),"_context_departments":", ".join(action_departments),"_context_priorities":", ".join(priorities)}
        # Apply project-level filters.
        include=True
        for fk,fv in [("closure_statuses",closure_state),("overall_readiness",overall)]:
            if selected.get(fk) and fv not in selected.get(fk): include=False
        for fk,vals in [("closure_domains",domains),("checklist_statuses",checklist_states),("action_statuses",action_states),("action_owners",action_owners),("departments",action_departments),("priorities",priorities)]:
            if selected.get(fk):
                hit=False
                for x in vals:
                    if x in selected.get(fk): hit=True
                if not hit: include=False
        if int(filters.get("ready_only") or 0)==1 and overall!="Ready for Closure": include=False
        if int(filters.get("not_ready_only") or 0)==1 and overall!="Not Ready": include=False
        if int(filters.get("outstanding_actions_only") or 0)==1 and open_actions<1: include=False
        if int(filters.get("overdue_actions_only") or 0)==1 and overdue_actions<1: include=False
        if int(filters.get("critical_blockers_only") or 0)==1 and critical_actions<1 and score<100: include=False
        if int(filters.get("pending_deliverables_only") or 0)==1 and openvals.get("deliverables",0)<1: include=False
        if int(filters.get("financial_attention_only") or 0)==1 and financial in ["Complete","Completed","Not Applicable"]: include=False
        if int(filters.get("quality_exceptions_only") or 0)==1 and not quality: include=False
        if filters.get("from_date") and row.get("planned_end_date") and str(row.get("planned_end_date"))<str(filters.get("from_date")): include=False
        if filters.get("to_date") and row.get("planned_end_date") and str(row.get("planned_end_date"))>str(filters.get("to_date")): include=False
        if include: rows.append(row)

    # Safe ordering.
    ordered=[]
    for r in rows:
        pos=0; inserted=False; rk=(0-int(r.get("attention_score") or 0),str(r.get("planned_end_date") or "9999-12-31"),str(r.get("project") or ""))
        for e in ordered:
            ek=(0-int(e.get("attention_score") or 0),str(e.get("planned_end_date") or "9999-12-31"),str(e.get("project") or ""))
            if rk<ek: ordered.insert(pos,r); inserted=True; break
            pos=pos+1
        if not inserted: ordered.append(r)
    rows=ordered

    exec_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":150},{"label":_("Project Name"),"fieldname":"project_name","fieldtype":"Data","width":220},{"label":_("Stage"),"fieldname":"stage","fieldtype":"Data","width":120},{"label":_("Project Manager"),"fieldname":"project_manager","fieldtype":"Link","options":"Employee","width":145},{"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":165},{"label":_("Planned End"),"fieldname":"planned_end_date","fieldtype":"Date","width":105},{"label":_("Implementation"),"fieldname":"implementation_status","fieldtype":"Data","width":125},{"label":_("Project Health"),"fieldname":"project_health","fieldtype":"Data","width":110},{"label":_("Activities %"),"fieldname":"activities_progress","fieldtype":"Percent","width":95},{"label":_("Indicators %"),"fieldname":"indicators_achievement","fieldtype":"Percent","width":95},{"label":_("Closure Status"),"fieldname":"closure_status","fieldtype":"Data","width":130},{"label":_("Readiness"),"fieldname":"overall_closure_status","fieldtype":"Data","width":150},{"label":_("Checklist %"),"fieldname":"checklist_completion","fieldtype":"Percent","width":100},{"label":_("Mandatory Pending"),"fieldname":"mandatory_pending","fieldtype":"Int","width":115},{"label":_("Outstanding Actions"),"fieldname":"outstanding_actions","fieldtype":"Int","width":120},{"label":_("Overdue Actions"),"fieldname":"overdue_actions","fieldtype":"Int","width":105},{"label":_("Critical Actions"),"fieldname":"critical_actions","fieldtype":"Int","width":105},{"label":_("Open Risks"),"fieldname":"open_risks","fieldtype":"Int","width":85},{"label":_("Open Issues"),"fieldname":"open_issues","fieldtype":"Int","width":85},{"label":_("Pending Deliverables"),"fieldname":"pending_deliverables","fieldtype":"Int","width":120},{"label":_("Pending Changes"),"fieldname":"pending_changes","fieldtype":"Int","width":105},{"label":_("Blockers"),"fieldname":"closure_blockers","fieldtype":"Int","width":80},{"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":260},{"label":_("Attention"),"fieldname":"management_attention","fieldtype":"Data","width":145}]
    check_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":145},{"label":_("Closure"),"fieldname":"closure","fieldtype":"Link","options":"Project Closure","width":170},{"label":_("Domain"),"fieldname":"domain","fieldtype":"Data","width":150},{"label":_("Item Code"),"fieldname":"item_code","fieldtype":"Data","width":90},{"label":_("Requirement"),"fieldname":"requirement","fieldtype":"Data","width":260},{"label":_("Mandatory"),"fieldname":"mandatory","fieldtype":"Check","width":85},{"label":_("Status"),"fieldname":"item_status","fieldtype":"Data","width":120},{"label":_("Completion Date"),"fieldname":"completion_date","fieldtype":"Date","width":115},{"label":_("Responsible"),"fieldname":"responsible_employee","fieldtype":"Link","options":"Employee","width":145},{"label":_("Department"),"fieldname":"responsible_department","fieldtype":"Link","options":"Department","width":145},{"label":_("Evidence"),"fieldname":"evidence","fieldtype":"Data","width":180},{"label":_("Notes"),"fieldname":"notes","fieldtype":"Data","width":220}]
    action_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":145},{"label":_("Closure"),"fieldname":"closure","fieldtype":"Link","options":"Project Closure","width":170},{"label":_("Action"),"fieldname":"action","fieldtype":"Data","width":150},{"label":_("Domain"),"fieldname":"domain","fieldtype":"Data","width":145},{"label":_("Action Title"),"fieldname":"action_title","fieldtype":"Data","width":250},{"label":_("Priority"),"fieldname":"priority","fieldtype":"Data","width":90},{"label":_("Status"),"fieldname":"action_status","fieldtype":"Data","width":110},{"label":_("Owner"),"fieldname":"action_owner","fieldtype":"Link","options":"Employee","width":145},{"label":_("Department"),"fieldname":"department","fieldtype":"Link","options":"Department","width":145},{"label":_("Due Date"),"fieldname":"due_date","fieldtype":"Date","width":105},{"label":_("Completion Date"),"fieldname":"completion_date","fieldtype":"Date","width":115},{"label":_("Monitoring"),"fieldname":"monitoring_status","fieldtype":"Data","width":115},{"label":_("Evidence"),"fieldname":"evidence","fieldtype":"Data","width":180},{"label":_("Notes"),"fieldname":"notes","fieldtype":"Data","width":220}]
    if view in ["Domain Readiness","Compliance and Records","Programme Completion","Financial Closeout","Partner Closeout","Assets and Handover","Sustainability and Transition"]:
        data_rows=check_rows; columns=check_cols
    elif view in ["Outstanding Actions","Critical Closure Blockers"]:
        data_rows=[]
        for r in action_rows:
            keep=True
            if view=="Critical Closure Blockers" and r.get("priority") not in ["Critical","Urgent"] and r.get("overdue_flag")!=1: keep=False
            if keep: data_rows.append(r)
        columns=action_cols
    else:
        data_rows=rows; columns=exec_cols

    projects_visible=[]
    for r in data_rows:
        if r.get("project") and r.get("project") not in projects_visible: projects_visible.append(r.get("project"))
    ready=0; not_ready=0; outstanding=0; mandatory_pending_total=0; overdue_total=0; critical_total=0; open_ri=0; pending_del=0; financial_attention=0; quality_total=0
    for r in rows:
        if r.get("overall_closure_status")=="Ready for Closure": ready=ready+1
        if r.get("overall_closure_status")=="Not Ready": not_ready=not_ready+1
        if r.get("overall_closure_status")=="Ready with Outstanding Actions": outstanding=outstanding+1
        mandatory_pending_total=mandatory_pending_total+int(r.get("mandatory_pending") or 0); overdue_total=overdue_total+int(r.get("overdue_actions") or 0); critical_total=critical_total+int(r.get("critical_actions") or 0); open_ri=open_ri+int(r.get("open_risks") or 0)+int(r.get("open_issues") or 0); pending_del=pending_del+int(r.get("pending_deliverables") or 0); quality_total=quality_total+int(r.get("quality_issue_count") or 0)
        if r.get("financial_status") not in ["Complete","Completed","Not Applicable"]: financial_attention=financial_attention+1
    report_summary=[{"value":len(projects_visible),"label":_("Projects"),"datatype":"Int","indicator":"blue"},{"value":ready,"label":_("Ready for Closure"),"datatype":"Int","indicator":"green"},{"value":not_ready,"label":_("Not Ready"),"datatype":"Int","indicator":"red"},{"value":outstanding,"label":_("Ready with Outstanding Actions"),"datatype":"Int","indicator":"orange"},{"value":mandatory_pending_total,"label":_("Mandatory Items Pending"),"datatype":"Int","indicator":"red"},{"value":overdue_total,"label":_("Overdue Actions"),"datatype":"Int","indicator":"red"},{"value":critical_total,"label":_("Critical Blockers"),"datatype":"Int","indicator":"red"},{"value":open_ri,"label":_("Open Risks and Issues"),"datatype":"Int","indicator":"orange"},{"value":pending_del,"label":_("Pending Deliverables"),"datatype":"Int","indicator":"orange"},{"value":financial_attention,"label":_("Financial Attention"),"datatype":"Int","indicator":"orange"},{"value":quality_total,"label":_("Quality Exceptions"),"datatype":"Int","indicator":"red" if quality_total else "green"}]
    chart={"data":{"labels":[_("Ready"),_("Not Ready"),_("Outstanding Actions"),_("Overdue Actions"),_("Critical Blockers"),_("Pending Deliverables")],"datasets":[{"name":_("Closure"),"values":[ready,not_ready,outstanding,overdue_total,critical_total,pending_del]}]},"type":"bar","height":260,"colors":["#2F80ED"]}
    message=_("Closure readiness is validated against checklist items, outstanding actions, open risks and issues, pending compliance deliverables, and pending change requests. A declared Ready for Closure status does not override unresolved blockers.")
    data=(columns,data_rows,message,chart,report_summary,1)
    return finalize_report_result(data or ([], []))
