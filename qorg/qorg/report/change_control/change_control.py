"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Project Change Request and Amendment Control v1.1 VERIFIED SCHEMA
    filters = filters or {}
    view = filters.get("view") or "Executive Change Assurance"
    today = frappe.utils.nowdate()
    include_completed = int(filters.get("include_completed") if filters.get("include_completed") not in (None, "") else 1)
    include_closed_projects = int(filters.get("include_closed_projects") or 0)

    selected = {}
    for key in ["projects","project_managers","stages","donors","change_categories","change_priorities","change_scopes","impact_levels","statuses","donor_approval_statuses","implementation_statuses","requested_by","implementation_responsibles","affected_item_types"]:
        raw = filters.get(key); vals = []
        if isinstance(raw,list):
            for item in raw:
                val = item.get("value") if isinstance(item,dict) else item
                if val and str(val) not in vals: vals.append(str(val))
        elif raw:
            for item in str(raw).split(","):
                val=item.strip()
                if val and val not in vals: vals.append(val)
        selected[key]=vals

    pmeta=frappe.get_meta("Project"); cmeta=frappe.get_meta("Project Change Request")
    pfields=["name","project_name","status","company"]
    for f in ["custom_project_stage","custom_project_manager","custom_calculated_project_health"]:
        if pmeta.has_field(f): pfields.append(f)
    pfilters={}
    if selected.get("projects"): pfilters["name"]=["in",selected.get("projects")]
    projects=frappe.get_list("Project",filters=pfilters,fields=pfields,limit_page_length=0)
    pmap={}; pnames=[]
    for p in projects:
        pn=p.get("name") or ""; stage=p.get("custom_project_stage") or p.get("status") or ""
        if not include_closed_projects and stage in ["Closed","Cancelled","Rejected"]: continue
        if selected.get("project_managers") and (p.get("custom_project_manager") or "") not in selected.get("project_managers"): continue
        if selected.get("stages") and stage not in selected.get("stages"): continue
        pmap[pn]=p; pnames.append(pn)

    donors={}
    if pnames and frappe.db.exists("DocType","Project Funding Source"):
        fm=frappe.get_meta("Project Funding Source"); ff=["parent"]
        if fm.has_field("donor"): ff.append("donor")
        for r in frappe.get_all("Project Funding Source",filters={"parent":["in",pnames],"parenttype":"Project"},fields=ff,limit_page_length=0):
            pn=r.get("parent") or ""; donor=r.get("donor") or ""
            if pn not in donors: donors[pn]=[]
            if donor and donor not in donors[pn]: donors[pn].append(donor)
    if selected.get("donors"):
        kept=[]
        for pn in pnames:
            hit=False
            for donor in donors.get(pn,[]):
                if donor in selected.get("donors"): hit=True
            if hit: kept.append(pn)
        pnames=kept

    base_fields=["name","project","docstatus","modified","creation"]
    possible_fields=["change_request_code","change_code","change_title","title","change_category","change_priority","change_scope","external_requirement","external_reference","change_reason","justification","description","requested_by","request_date","requested_on","status","workflow_state","overall_impact_level","budget_change_amount","currency","donor_approval_required","donor_approval_status","donor_approval_date","donor_approval_reference","donor_response_notes","decision_date","decision_by","decision_notes","approval_date","approved_by","rejection_reason","implementation_responsible","implementation_status","target_implementation_date","actual_implementation_date","change_applied","verification_status","verified_by","verified_on","implementation_notes","monitoring_status","monitoring_days","monitoring_message","affected_items"]
    # Only select physical database columns. Table and layout fields exist in Meta but are not SQL columns.
    cfields=[]
    for f in base_fields:
        if f in ["name","docstatus","modified","creation"]:
            cfields.append(f)
        elif cmeta.has_field(f):
            field_definition=cmeta.get_field(f)
            if field_definition and field_definition.fieldtype not in ["Table","Table MultiSelect","Section Break","Column Break","Tab Break","HTML","Button","Heading","Fold"] and int(field_definition.is_virtual or 0)==0:
                cfields.append(f)
    for f in possible_fields:
        if cmeta.has_field(f):
            field_definition=cmeta.get_field(f)
            if field_definition and field_definition.fieldtype not in ["Table","Table MultiSelect","Section Break","Column Break","Tab Break","HTML","Button","Heading","Fold"] and int(field_definition.is_virtual or 0)==0 and f not in cfields:
                cfields.append(f)
    cf={"docstatus":["<",2]}
    # An empty permitted/filtered project set never broadens the report.
    cf["project"]=["in",pnames]
    changes=frappe.get_list("Project Change Request",filters=cf,fields=cfields,order_by="modified desc",limit_page_length=0) if pnames else []

    # Discover the affected-item child table and fields dynamically.
    child_dt=""; child_parentfield=""
    for df in cmeta.fields:
        if df.fieldtype=="Table" and df.options:
            text=(str(df.fieldname or "")+" "+str(df.label or "")+" "+str(df.options or "")).lower()
            if "affected" in text or "change" in text:
                child_dt=df.options; child_parentfield=df.fieldname; break
    if not child_dt and frappe.db.exists("DocType","Change Affected Item"): child_dt="Change Affected Item"
    child_map={}; change_names=[]
    for c in changes: change_names.append(c.get("name"))
    if child_dt and change_names:
        imeta=frappe.get_meta(child_dt); ifields=["name","parent","idx"]
        for f in ["affected_item_type","item_type","reference_doctype","affected_doctype","affected_item","reference_name","document_name","item_name","change_description","before_value","after_value","impact_description","implementation_status","applied","notes"]:
            if imeta.has_field(f):
                item_field_definition=imeta.get_field(f)
                if item_field_definition and item_field_definition.fieldtype not in ["Table","Table MultiSelect","Section Break","Column Break","Tab Break","HTML","Button","Heading","Fold"] and int(item_field_definition.is_virtual or 0)==0:
                    ifields.append(f)
        for i in frappe.get_all(child_dt,filters={"parent":["in",change_names],"parenttype":"Project Change Request"},fields=ifields,order_by="parent asc, idx asc",limit_page_length=0):
            pn=i.get("parent") or ""
            if pn not in child_map: child_map[pn]=[]
            child_map[pn].append(i)

    rows=[]; summaries={}
    for c in changes:
        pn=c.get("project") or ""
        if pn not in pmap: continue
        state=c.get("status") or ("Submitted" if int(c.get("docstatus") or 0)==1 else "Draft")
        donor_status=c.get("donor_approval_status") or "Not Required"
        impl_status=c.get("implementation_status") or ("Implemented" if int(c.get("change_applied") or 0)==1 else "Not Started")
        category=c.get("change_category") or ""; priority=c.get("change_priority") or ""; scope=c.get("change_scope") or ""; impact=c.get("overall_impact_level") or ""
        pairs=[("change_categories",category),("change_priorities",priority),("change_scopes",scope),("impact_levels",impact),("statuses",state),("donor_approval_statuses",donor_status),("implementation_statuses",impl_status),("requested_by",c.get("requested_by") or ""),("implementation_responsibles",c.get("implementation_responsible") or "")]
        skip=False
        for fk,fv in pairs:
            if selected.get(fk) and fv not in selected.get(fk): skip=True
        if skip: continue
        terminal=state in ["Rejected","Cancelled"] or impl_status in ["Implemented","Verified","Completed"]
        if not include_completed and terminal: continue
        rdate=c.get("request_date") or c.get("requested_on") or c.get("creation")
        if filters.get("from_date") and rdate and str(rdate)<str(filters.get("from_date")): continue
        if filters.get("to_date") and rdate and str(rdate)>str(filters.get("to_date")): continue
        items=child_map.get(c.get("name"),[]); item_types=[]; item_refs=[]; applied_items=0
        for i in items:
            typ=i.get("affected_item_type") or i.get("item_type") or i.get("reference_doctype") or i.get("affected_doctype") or ""
            ref=i.get("affected_item") or i.get("reference_name") or i.get("document_name") or i.get("item_name") or ""
            if typ and typ not in item_types: item_types.append(typ)
            if ref and ref not in item_refs: item_refs.append(ref)
            if int(i.get("applied") or 0)==1 or i.get("implementation_status") in ["Implemented","Applied","Completed"]: applied_items=applied_items+1
        if selected.get("affected_item_types"):
            hit=False
            for typ in item_types:
                if typ in selected.get("affected_item_types"): hit=True
            if not hit: continue
        donor_required=int(c.get("donor_approval_required") or 0)==1
        donor_pending=donor_required and donor_status not in ["Approved","Not Required","Waived"]
        approved=state in ["Approved","Authorized"]
        implemented=impl_status in ["Implemented","Verified","Completed"] or int(c.get("change_applied") or 0)==1
        overdue=False; days=0
        target=c.get("target_implementation_date")
        if target and not implemented:
            days=frappe.utils.date_diff(target,today)
            if days<0: overdue=True
        high_impact=impact in ["High","Critical","Major"] or priority in ["High","Urgent","Critical"]
        budget_change=category in ["Budget","Project Budget","Budget Reallocation","Budget Change"] or float(c.get("budget_change_amount") or 0)!=0
        quality=[]
        if not c.get("change_reason") and not c.get("justification") and not c.get("description"): quality.append("Missing Change Justification")
        if donor_required and donor_status in ["","Not Required"]: quality.append("Donor Approval Required but Status Missing")
        if donor_status=="Approved" and not c.get("donor_approval_date"): quality.append("Donor Approved Without Approval Date")
        if approved and not c.get("decision_date") and not c.get("approval_date"): quality.append("Approved Without Decision Date")
        if state=="Rejected" and not c.get("rejection_reason") and not c.get("decision_notes"): quality.append("Rejected Without Rationale")
        if budget_change and float(c.get("budget_change_amount") or 0)==0: quality.append("Budget Change Without Amount")
        if not items: quality.append("No Affected Items Recorded")
        if int(c.get("external_requirement") or 0)==1 and not c.get("external_reference"): quality.append("External Requirement Without Reference")
        if implemented and not c.get("actual_implementation_date"): quality.append("Implemented Without Actual Date")
        if int(c.get("change_applied") or 0)==1 and not implemented: quality.append("Applied Flag Conflicts with Implementation Status")
        if implemented and not approved: quality.append("Implemented Before Approval")
        if donor_required and implemented and donor_status!="Approved": quality.append("Implemented Before Donor Approval")
        if approved and not implemented and not target: quality.append("Approved Without Target Implementation Date")
        score=0; attention="No Immediate Issue"
        if (high_impact and donor_pending) or (implemented and not approved): score=100; attention="Critical Attention"
        elif overdue or donor_pending or (approved and not implemented): score=80; attention="Review Required"
        elif quality: score=60; attention="Monitor"
        if int(filters.get("pending_approval_only") or 0)==1 and (approved or state in ["Rejected","Cancelled"]): continue
        if int(filters.get("pending_donor_approval_only") or 0)==1 and not donor_pending: continue
        if int(filters.get("approved_not_implemented_only") or 0)==1 and not (approved and not implemented): continue
        if int(filters.get("overdue_implementation_only") or 0)==1 and not overdue: continue
        if int(filters.get("high_critical_impact_only") or 0)==1 and not high_impact: continue
        if int(filters.get("budget_changes_only") or 0)==1 and not budget_change: continue
        if int(filters.get("quality_exceptions_only") or 0)==1 and not quality: continue
        p=pmap.get(pn); dv=", ".join(donors.get(pn,[])); title=c.get("change_title") or c.get("title") or c.get("name")
        processing_days=0
        decision_date=c.get("decision_date") or c.get("approval_date")
        if rdate and decision_date: processing_days=frappe.utils.date_diff(decision_date,rdate)
        row={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","donors":dv,"change_request":c.get("name"),"change_code":c.get("change_request_code") or c.get("change_code") or "","change_title":title,"change_category":category,"change_priority":priority,"change_scope":scope,"overall_impact_level":impact,"status":state,"request_date":rdate,"requested_by":c.get("requested_by") or "","justification":c.get("change_reason") or c.get("justification") or c.get("description") or "","budget_change_amount":float(c.get("budget_change_amount") or 0),"currency":c.get("currency") or "","donor_approval_required":1 if donor_required else 0,"donor_approval_status":donor_status,"donor_approval_date":c.get("donor_approval_date"),"donor_approval_reference":c.get("donor_approval_reference") or "","decision_date":decision_date,"decision_by":c.get("decision_by") or c.get("approved_by") or "","implementation_responsible":c.get("implementation_responsible") or "","implementation_status":impl_status,"target_implementation_date":target,"actual_implementation_date":c.get("actual_implementation_date"),"change_applied":int(c.get("change_applied") or 0),"affected_item_count":len(items),"affected_item_types":", ".join(item_types),"affected_items":", ".join(item_refs),"applied_item_count":applied_items,"processing_days":processing_days,"implementation_days":days,"approved_flag":1 if approved else 0,"rejected_flag":1 if state=="Rejected" else 0,"cancelled_flag":1 if state=="Cancelled" else 0,"donor_pending_flag":1 if donor_pending else 0,"implemented_flag":1 if implemented else 0,"approved_not_implemented_flag":1 if approved and not implemented else 0,"overdue_flag":1 if overdue else 0,"high_impact_flag":1 if high_impact else 0,"budget_change_flag":1 if budget_change else 0,"quality_issue_count":len(quality),"quality_flags":"; ".join(quality),"attention_score":score,"management_attention":attention,"_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":dv,"_context_change_categories":category,"_context_change_priorities":priority,"_context_change_scopes":scope,"_context_impact_levels":impact,"_context_statuses":state,"_context_donor_approval_statuses":donor_status,"_context_implementation_statuses":impl_status,"_context_requested_by":c.get("requested_by") or "","_context_implementation_responsibles":c.get("implementation_responsible") or "","_context_affected_item_types":", ".join(item_types)}
        rows.append(row)
        if pn not in summaries:
            summaries[pn]={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","donors":dv,"total_changes":0,"pending_review":0,"pending_approval":0,"approved_changes":0,"rejected_changes":0,"cancelled_changes":0,"pending_donor_approval":0,"approved_not_implemented":0,"overdue_implementation":0,"implemented_changes":0,"high_critical_impact":0,"budget_change_amount":0.0,"affected_items":0,"processing_days_total":0,"processing_days_count":0,"quality_issues":0,"attention_score":0,"management_attention":"No Immediate Issue","_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":dv,"_context_change_categories":"","_context_change_priorities":"","_context_change_scopes":"","_context_impact_levels":"","_context_statuses":"","_context_donor_approval_statuses":"","_context_implementation_statuses":"","_context_requested_by":"","_context_implementation_responsibles":"","_context_affected_item_types":""}
        s=summaries.get(pn)
        pending_review=state in ["Draft","Submitted","Under Review","Assessment","Under Assessment"]
        pending_approval=state in ["Pending Approval","Awaiting Approval","Under Approval"]
        for key,val in [("total_changes",1),("pending_review",1 if pending_review else 0),("pending_approval",1 if pending_approval else 0),("approved_changes",1 if approved else 0),("rejected_changes",1 if state=="Rejected" else 0),("cancelled_changes",1 if state=="Cancelled" else 0),("pending_donor_approval",1 if donor_pending else 0),("approved_not_implemented",1 if approved and not implemented else 0),("overdue_implementation",1 if overdue else 0),("implemented_changes",1 if implemented else 0),("high_critical_impact",1 if high_impact else 0),("affected_items",len(items)),("quality_issues",len(quality))]: s[key]=s.get(key,0)+val
        s["budget_change_amount"]=s.get("budget_change_amount",0.0)+float(c.get("budget_change_amount") or 0)
        if processing_days>0: s["processing_days_total"]=s.get("processing_days_total",0)+processing_days; s["processing_days_count"]=s.get("processing_days_count",0)+1
        if score>s.get("attention_score",0): s["attention_score"]=score; s["management_attention"]=attention
        for ck,cv in [("_context_change_categories",category),("_context_change_priorities",priority),("_context_change_scopes",scope),("_context_impact_levels",impact),("_context_statuses",state),("_context_donor_approval_statuses",donor_status),("_context_implementation_statuses",impl_status),("_context_requested_by",c.get("requested_by") or ""),("_context_implementation_responsibles",c.get("implementation_responsible") or ""),("_context_affected_item_types",", ".join(item_types))]:
            vals=[]
            for x in str(s.get(ck) or "").split(","):
                if x.strip() and x.strip() not in vals: vals.append(x.strip())
            for x in str(cv or "").split(","):
                if x.strip() and x.strip() not in vals: vals.append(x.strip())
            s[ck]=", ".join(vals)

    for pn in pnames:
        if pn not in summaries:
            p=pmap.get(pn); summaries[pn]={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","donors":", ".join(donors.get(pn,[])),"total_changes":0,"pending_review":0,"pending_approval":0,"approved_changes":0,"rejected_changes":0,"cancelled_changes":0,"pending_donor_approval":0,"approved_not_implemented":0,"overdue_implementation":0,"implemented_changes":0,"high_critical_impact":0,"budget_change_amount":0.0,"affected_items":0,"average_processing_days":0.0,"quality_issues":0,"attention_score":0,"management_attention":"No Change Requests Recorded","_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":", ".join(donors.get(pn,[])),"_context_change_categories":"","_context_change_priorities":"","_context_change_scopes":"","_context_impact_levels":"","_context_statuses":"","_context_donor_approval_statuses":"","_context_implementation_statuses":"","_context_requested_by":"","_context_implementation_responsibles":"","_context_affected_item_types":""}
    execrows=[]
    for pn in summaries:
        s=summaries.get(pn); count=s.get("processing_days_count",0); s["average_processing_days"]=round(float(s.get("processing_days_total",0))/float(count),2) if count else 0.0; execrows.append(s)

    # View logic.
    filtered=[]
    for r in rows:
        keep=True
        if view=="Donor Amendment Control": keep=r.get("donor_approval_required")==1 or bool(r.get("donors"))
        elif view=="Impact Analysis": keep=bool(r.get("overall_impact_level")) or r.get("affected_item_count",0)>0
        elif view=="Budget Change Analysis": keep=r.get("budget_change_flag")==1
        elif view=="Schedule and Scope Changes": keep=r.get("change_category") in ["Project Duration","Scope","Timeline","Schedule"] or r.get("change_scope") not in ["","Single Project Element"]
        elif view=="Donor Approval Tracking": keep=r.get("donor_approval_required")==1
        elif view=="Implementation Follow-up": keep=r.get("approved_flag")==1 or r.get("implementation_status") not in ["","Not Started"]
        elif view=="Affected Items Traceability": keep=r.get("affected_item_count",0)>0
        elif view=="Data Quality and Control Gaps": keep=r.get("quality_issue_count",0)>0
        if keep: filtered.append(r)
    rows=filtered

    ordered=[]
    for r in rows:
        pos=0; inserted=False; rk=(0-int(r.get("attention_score") or 0),str(r.get("target_implementation_date") or "9999-12-31"),str(r.get("project") or ""))
        for e in ordered:
            ek=(0-int(e.get("attention_score") or 0),str(e.get("target_implementation_date") or "9999-12-31"),str(e.get("project") or ""))
            if rk<ek: ordered.insert(pos,r); inserted=True; break
            pos=pos+1
        if not inserted: ordered.append(r)
    rows=ordered

    exec_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":150},{"label":_("Project Name"),"fieldname":"project_name","fieldtype":"Data","width":220},{"label":_("Stage"),"fieldname":"stage","fieldtype":"Data","width":120},{"label":_("Project Manager"),"fieldname":"project_manager","fieldtype":"Link","options":"Employee","width":145},{"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":170},{"label":_("Total"),"fieldname":"total_changes","fieldtype":"Int","width":70},{"label":_("Pending Review"),"fieldname":"pending_review","fieldtype":"Int","width":100},{"label":_("Pending Approval"),"fieldname":"pending_approval","fieldtype":"Int","width":105},{"label":_("Approved"),"fieldname":"approved_changes","fieldtype":"Int","width":85},{"label":_("Pending Donor"),"fieldname":"pending_donor_approval","fieldtype":"Int","width":100},{"label":_("Approved Not Implemented"),"fieldname":"approved_not_implemented","fieldtype":"Int","width":145},{"label":_("Overdue Implementation"),"fieldname":"overdue_implementation","fieldtype":"Int","width":135},{"label":_("High / Critical"),"fieldname":"high_critical_impact","fieldtype":"Int","width":105},{"label":_("Budget Change"),"fieldname":"budget_change_amount","fieldtype":"Float","precision":2,"width":120},{"label":_("Affected Items"),"fieldname":"affected_items","fieldtype":"Int","width":100},{"label":_("Avg Processing Days"),"fieldname":"average_processing_days","fieldtype":"Float","width":120},{"label":_("Quality Issues"),"fieldname":"quality_issues","fieldtype":"Int","width":100},{"label":_("Attention"),"fieldname":"management_attention","fieldtype":"Data","width":145}]
    detail_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":145},{"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":165},{"label":_("Change Request"),"fieldname":"change_request","fieldtype":"Link","options":"Project Change Request","width":170},{"label":_("Code"),"fieldname":"change_code","fieldtype":"Data","width":90},{"label":_("Title"),"fieldname":"change_title","fieldtype":"Data","width":220},{"label":_("Category"),"fieldname":"change_category","fieldtype":"Data","width":145},{"label":_("Priority"),"fieldname":"change_priority","fieldtype":"Data","width":95},{"label":_("Scope"),"fieldname":"change_scope","fieldtype":"Data","width":145},{"label":_("Impact"),"fieldname":"overall_impact_level","fieldtype":"Data","width":95},{"label":_("Status"),"fieldname":"status","fieldtype":"Data","width":125},{"label":_("Donor Approval"),"fieldname":"donor_approval_status","fieldtype":"Data","width":125},{"label":_("Implementation"),"fieldname":"implementation_status","fieldtype":"Data","width":125},{"label":_("Target Date"),"fieldname":"target_implementation_date","fieldtype":"Date","width":110},{"label":_("Actual Date"),"fieldname":"actual_implementation_date","fieldtype":"Date","width":110},{"label":_("Budget Change"),"fieldname":"budget_change_amount","fieldtype":"Float","precision":2,"width":115},{"label":_("Affected Items"),"fieldname":"affected_item_count","fieldtype":"Int","width":95},{"label":_("Affected Types"),"fieldname":"affected_item_types","fieldtype":"Data","width":200},{"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":250},{"label":_("Attention"),"fieldname":"management_attention","fieldtype":"Data","width":140}]
    if view=="Affected Items Traceability": detail_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":145},{"label":_("Change Request"),"fieldname":"change_request","fieldtype":"Link","options":"Project Change Request","width":170},{"label":_("Title"),"fieldname":"change_title","fieldtype":"Data","width":220},{"label":_("Status"),"fieldname":"status","fieldtype":"Data","width":120},{"label":_("Affected Count"),"fieldname":"affected_item_count","fieldtype":"Int","width":100},{"label":_("Affected Types"),"fieldname":"affected_item_types","fieldtype":"Data","width":220},{"label":_("Affected Items"),"fieldname":"affected_items","fieldtype":"Data","width":260},{"label":_("Applied Items"),"fieldname":"applied_item_count","fieldtype":"Int","width":100},{"label":_("Implementation"),"fieldname":"implementation_status","fieldtype":"Data","width":125},{"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":250}]
    if view=="Full": detail_cols=detail_cols+[{"label":_("Requested By"),"fieldname":"requested_by","fieldtype":"Data","width":140},{"label":_("Request Date"),"fieldname":"request_date","fieldtype":"Date","width":105},{"label":_("Justification"),"fieldname":"justification","fieldtype":"Data","width":260},{"label":_("Donor Approval Date"),"fieldname":"donor_approval_date","fieldtype":"Date","width":120},{"label":_("Donor Reference"),"fieldname":"donor_approval_reference","fieldtype":"Data","width":150},{"label":_("Decision Date"),"fieldname":"decision_date","fieldtype":"Date","width":105},{"label":_("Decision By"),"fieldname":"decision_by","fieldtype":"Data","width":140},{"label":_("Implementation Responsible"),"fieldname":"implementation_responsible","fieldtype":"Data","width":165},{"label":_("Processing Days"),"fieldname":"processing_days","fieldtype":"Int","width":105}]
    if view in ["Executive Change Assurance","Project Comparison"]: data_rows=execrows; columns=exec_cols
    else: data_rows=rows; columns=detail_cols

    visible=[]
    for r in data_rows:
        if r.get("project") and r.get("project") not in visible: visible.append(r.get("project"))
    total=len(rows); pending=0; donor_pending=0; approved=0; rejected=0; not_impl=0; overdue=0; high=0; implemented=0; quality=0
    for r in rows:
        if not r.get("approved_flag") and not r.get("rejected_flag") and not r.get("cancelled_flag"): pending=pending+1
        donor_pending=donor_pending+int(r.get("donor_pending_flag") or 0); approved=approved+int(r.get("approved_flag") or 0); rejected=rejected+int(r.get("rejected_flag") or 0); not_impl=not_impl+int(r.get("approved_not_implemented_flag") or 0); overdue=overdue+int(r.get("overdue_flag") or 0); high=high+int(r.get("high_impact_flag") or 0); implemented=implemented+int(r.get("implemented_flag") or 0); quality=quality+int(r.get("quality_issue_count") or 0)
    report_summary=[{"value":len(visible),"label":_("Projects"),"datatype":"Int","indicator":"blue"},{"value":total,"label":_("Change Requests"),"datatype":"Int","indicator":"blue"},{"value":pending,"label":_("Pending Decisions"),"datatype":"Int","indicator":"orange"},{"value":donor_pending,"label":_("Pending Donor Approval"),"datatype":"Int","indicator":"orange"},{"value":approved,"label":_("Approved"),"datatype":"Int","indicator":"green"},{"value":rejected,"label":_("Rejected"),"datatype":"Int","indicator":"red"},{"value":not_impl,"label":_("Approved Not Implemented"),"datatype":"Int","indicator":"orange"},{"value":overdue,"label":_("Overdue Implementation"),"datatype":"Int","indicator":"red"},{"value":high,"label":_("High / Critical Impact"),"datatype":"Int","indicator":"red"},{"value":implemented,"label":_("Implemented"),"datatype":"Int","indicator":"green"},{"value":quality,"label":_("Quality Exceptions"),"datatype":"Int","indicator":"red" if quality else "green"}]
    chart={"data":{"labels":[_("Pending"),_("Pending Donor"),_("Approved"),_("Approved Not Implemented"),_("Overdue"),_("Implemented")],"datasets":[{"name":_("Changes"),"values":[pending,donor_pending,approved,not_impl,overdue,implemented]}]},"type":"bar","height":260,"colors":["#2F80ED"]}
    message=_("Separates internal approval, donor approval, implementation, baseline application and verification. Donor context is project-level unless a direct donor field exists in the deployed Change Request schema.")
    data=(columns,data_rows,message,chart,report_summary,1)
    return finalize_report_result(data or ([], []))
