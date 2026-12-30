"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Project Compliance and Deliverables Assurance v1.1 FORMATTER FIX
    filters = filters or {}
    view = filters.get("view") or "Executive Assurance"
    today = frappe.utils.nowdate()
    include_completed = int(filters.get("include_completed") if filters.get("include_completed") not in (None, "") else 1)
    include_closed_projects = int(filters.get("include_closed_projects") or 0)

    # Normalize MultiSelectList filters.
    selected = {}
    for key in ["projects","project_managers","stages","donors","partners","deliverable_types","responsible_employees","review_responsibles","statuses","monitoring_statuses","attachment_statuses"]:
        raw = filters.get(key)
        vals = []
        if isinstance(raw, list):
            for item in raw:
                val = item.get("value") if isinstance(item, dict) else item
                if val and str(val) not in vals: vals.append(str(val))
        elif raw:
            for item in str(raw).split(","):
                val = item.strip()
                if val and val not in vals: vals.append(val)
        selected[key] = vals

    pmeta = frappe.get_meta("Project")
    dmeta = frappe.get_meta("Project Compliance Deliverable")
    ameta = frappe.get_meta("Deliverable Requirement")

    pfields = ["name","project_name","status","company"]
    for f in ["custom_project_stage","custom_project_manager","custom_calculated_project_health"]:
        if pmeta.has_field(f): pfields.append(f)
    pfilters = {}
    if selected.get("projects"): pfilters["name"] = ["in",selected.get("projects")]
    projects = frappe.get_list("Project",filters=pfilters,fields=pfields,limit_page_length=0)
    pmap = {}; pnames = []
    for p in projects:
        pn = p.get("name") or ""; stage = p.get("custom_project_stage") or p.get("status") or ""
        if not include_closed_projects and stage in ["Closed","Cancelled","Rejected"]: continue
        if selected.get("project_managers") and (p.get("custom_project_manager") or "") not in selected.get("project_managers"): continue
        if selected.get("stages") and stage not in selected.get("stages"): continue
        pmap[pn]=p; pnames.append(pn)

    donors={}; partners={}
    if pnames and frappe.db.exists("DocType","Project Funding Source"):
        fm=frappe.get_meta("Project Funding Source"); ff=["parent"]
        if fm.has_field("donor"): ff.append("donor")
        for r in frappe.get_all("Project Funding Source",filters={"parent":["in",pnames],"parenttype":"Project"},fields=ff,limit_page_length=0):
            pn=r.get("parent") or ""; val=r.get("donor") or ""
            if pn not in donors: donors[pn]=[]
            if val and val not in donors[pn]: donors[pn].append(val)
    if pnames and frappe.db.exists("DocType","Project Partner"):
        pm=frappe.get_meta("Project Partner"); pf=["parent"]
        for f in ["partner","implementation_partner"]:
            if pm.has_field(f): pf.append(f)
        for r in frappe.get_all("Project Partner",filters={"parent":["in",pnames],"parenttype":"Project"},fields=pf,limit_page_length=0):
            pn=r.get("parent") or ""; val=r.get("partner") or r.get("implementation_partner") or ""
            if pn not in partners: partners[pn]=[]
            if val and val not in partners[pn]: partners[pn].append(val)

    kept=[]
    for pn in pnames:
        ok=True
        if selected.get("donors"):
            ok=False
            for v in donors.get(pn,[]):
                if v in selected.get("donors"): ok=True; break
        if ok and selected.get("partners"):
            ok=False
            for v in partners.get(pn,[]):
                if v in selected.get("partners"): ok=True; break
        if ok: kept.append(pn)
    pnames=kept

    dfields=["name","project","docstatus","modified"]
    for f in ["deliverable_code","deliverable_title","deliverable_type","description","special_instructions","responsible_employee","responsible_department","review_responsible","review_department","reporting_period_start","reporting_period_end","internal_review_due_date","submission_due_date","revision_due_date","submission_date","submitted_by","response_date","approval_date","response_notes","workflow_state","status","monitoring_status","monitoring_days","monitoring_message","creation"]:
        if dmeta.has_field(f): dfields.append(f)
    dfilters={"docstatus":["<",2]}
    # An empty permitted/filtered project set never broadens the report.
    dfilters["project"]=["in",pnames]
    dels=frappe.get_list("Project Compliance Deliverable",filters=dfilters,fields=dfields,order_by="submission_due_date asc, modified desc",limit_page_length=0) if pnames else []

    anames=[]
    for d in dels: anames.append(d.get("name"))
    afields=["name","parent","idx"]
    for f in ["requirement_title","requirement_type","mandatory","attachment_status","attachment","document_reference","requirement_description"]:
        if ameta.has_field(f): afields.append(f)
    amap={}
    if anames:
        for a in frappe.get_all("Deliverable Requirement",filters={"parent":["in",anames],"parenttype":"Project Compliance Deliverable"},fields=afields,order_by="parent asc, idx asc",limit_page_length=0):
            pn=a.get("parent") or ""
            if pn not in amap: amap[pn]=[]
            amap[pn].append(a)

    rows=[]; summaries={}
    for d in dels:
        pn=d.get("project") or ""
        if pn not in pmap: continue
        state=d.get("status") or ("Submitted" if int(d.get("docstatus") or 0)==1 else "Draft"); mon=d.get("monitoring_status") or "Not Assessed"
        if not include_completed and state in ["Approved","Waived","Rejected","Cancelled"]: continue
        pairs=[("deliverable_types",d.get("deliverable_type") or ""),("responsible_employees",d.get("responsible_employee") or ""),("review_responsibles",d.get("review_responsible") or ""),("statuses",state),("monitoring_statuses",mon)]
        skip=False
        for fk,fv in pairs:
            if selected.get(fk) and fv not in selected.get(fk): skip=True
        if skip: continue
        rdate=d.get("submission_due_date") or d.get("internal_review_due_date") or d.get("submission_date") or d.get("creation")
        if filters.get("from_date") and rdate and str(rdate)<str(filters.get("from_date")): continue
        if filters.get("to_date") and rdate and str(rdate)>str(filters.get("to_date")): continue
        req=0; mandatory=0; provided=0; accepted=0; missing=0; revatt=0; astates=[]; atypes=[]
        for a in amap.get(d.get("name"),[]):
            req=req+1; ast=a.get("attachment_status") or "Not Attached"; typ=a.get("requirement_type") or ""
            if ast not in astates: astates.append(ast)
            if typ and typ not in atypes: atypes.append(typ)
            if int(a.get("mandatory") or 0)==1: mandatory=mandatory+1
            if a.get("attachment") or a.get("document_reference"): provided=provided+1
            if ast in ["Accepted","Not Applicable"]: accepted=accepted+1
            if int(a.get("mandatory") or 0)==1 and ast!="Not Applicable" and not a.get("attachment") and not a.get("document_reference"): missing=missing+1
            if ast=="Revision Required": revatt=revatt+1
        if selected.get("attachment_statuses"):
            hit=False
            for x in astates:
                if x in selected.get("attachment_statuses"): hit=True
            if not hit: continue
        evidence=round(float(provided)*100.0/float(req),2) if req else (100.0 if state in ["Approved","Waived"] else 0.0)
        due=d.get("submission_due_date") or ""; days=frappe.utils.date_diff(due,today) if due else 0
        ontime=1 if d.get("submission_date") and due and str(d.get("submission_date"))<=str(due) else 0
        terminal=state in ["Approved","Waived","Rejected","Cancelled"]; overdue=mon in ["Overdue","Critical"]; soon=mon in ["Due Soon","Internal Review Due"]
        revision=state=="Revision Required" or revatt>0; rejected=state=="Rejected"; approved=state=="Approved"; waived=state=="Waived"; awaiting=state=="Awaiting Response"
        q=[]
        if not due: q.append("Missing Submission Due Date")
        if not d.get("responsible_employee"): q.append("Missing Responsible Employee")
        if req==0: q.append("No Attachment Requirements Defined")
        if missing>0: q.append("Missing Mandatory Evidence")
        if approved and accepted<mandatory: q.append("Approved with Unaccepted Mandatory Evidence")
        if state in ["Awaiting Response","Revision Required","Approved","Waived","Rejected"] and not d.get("submission_date"): q.append("Submitted State Without Submission Date")
        if approved and not d.get("approval_date"): q.append("Approved Without Approval Date")
        if d.get("submission_date") and d.get("approval_date") and str(d.get("approval_date"))<str(d.get("submission_date")): q.append("Approval Before Submission")
        if d.get("reporting_period_start") and d.get("reporting_period_end") and str(d.get("reporting_period_end"))<str(d.get("reporting_period_start")): q.append("Invalid Reporting Period")
        if d.get("internal_review_due_date") and due and str(d.get("internal_review_due_date"))>str(due): q.append("Internal Review After Submission Due Date")
        score=0; attention="No Immediate Issue"
        if mon=="Critical" or rejected: score=100; attention="Critical Attention"
        elif overdue or revision or missing>0: score=80; attention="Review Required"
        elif soon or awaiting or q: score=60; attention="Monitor"
        p=pmap.get(pn); dv=", ".join(donors.get(pn,[])); pv=", ".join(partners.get(pn,[]))
        row={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","company":p.get("company") or "","donors":dv,"partners":pv,"deliverable":d.get("name"),"deliverable_code":d.get("deliverable_code") or "","deliverable_title":d.get("deliverable_title") or d.get("name"),"deliverable_type":d.get("deliverable_type") or "","description":d.get("description") or "","special_instructions":d.get("special_instructions") or "","responsible_employee":d.get("responsible_employee") or "","responsible_department":d.get("responsible_department") or "","review_responsible":d.get("review_responsible") or "","review_department":d.get("review_department") or "","reporting_period_start":d.get("reporting_period_start"),"reporting_period_end":d.get("reporting_period_end"),"internal_review_due_date":d.get("internal_review_due_date"),"submission_due_date":due,"revision_due_date":d.get("revision_due_date"),"submission_date":d.get("submission_date"),"submitted_by":d.get("submitted_by") or "","response_date":d.get("response_date"),"approval_date":d.get("approval_date"),"response_notes":d.get("response_notes") or "","status":state,"monitoring_status":mon,"monitoring_days":d.get("monitoring_days") or days,"monitoring_message":d.get("monitoring_message") or "","required_attachments":req,"mandatory_attachments":mandatory,"provided_attachments":provided,"accepted_attachments":accepted,"missing_mandatory":missing,"revision_attachments":revatt,"evidence_completeness":evidence,"attachment_statuses":", ".join(astates),"attachment_types":", ".join(atypes),"days_to_due":days,"submitted_on_time":ontime,"approved_flag":1 if approved else 0,"waived_flag":1 if waived else 0,"pending_flag":0 if terminal else 1,"overdue_flag":1 if overdue else 0,"due_soon_flag":1 if soon else 0,"revision_flag":1 if revision else 0,"rejected_flag":1 if rejected else 0,"quality_issue_count":len(q),"quality_flags":"; ".join(q),"attention_score":score,"management_attention":attention,"_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":dv,"_context_partners":pv,"_context_deliverable_types":d.get("deliverable_type") or "","_context_responsible_employees":d.get("responsible_employee") or "","_context_review_responsibles":d.get("review_responsible") or "","_context_statuses":state,"_context_monitoring_statuses":mon,"_context_attachment_statuses":", ".join(astates)}
        rows.append(row)
        if pn not in summaries:
            summaries[pn]={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","donors":dv,"partners":pv,"required_deliverables":0,"approved_deliverables":0,"waived_deliverables":0,"pending_deliverables":0,"due_soon_deliverables":0,"overdue_deliverables":0,"revision_deliverables":0,"rejected_deliverables":0,"missing_evidence":0,"quality_issues":0,"submitted_count":0,"on_time_count":0,"evidence_total":0.0,"evidence_count":0,"attention_score":0,"management_attention":"No Immediate Issue","_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":dv,"_context_partners":pv,"_context_deliverable_types":"","_context_responsible_employees":"","_context_review_responsibles":"","_context_statuses":"","_context_monitoring_statuses":"","_context_attachment_statuses":""}
        s=summaries.get(pn)
        for key,val in [("required_deliverables",1),("approved_deliverables",1 if approved else 0),("waived_deliverables",1 if waived else 0),("pending_deliverables",0 if terminal else 1),("due_soon_deliverables",1 if soon else 0),("overdue_deliverables",1 if overdue else 0),("revision_deliverables",1 if revision else 0),("rejected_deliverables",1 if rejected else 0),("missing_evidence",missing),("quality_issues",len(q)),("submitted_count",1 if d.get("submission_date") else 0),("on_time_count",ontime),("evidence_count",1)]: s[key]=s.get(key,0)+val
        s["evidence_total"]=s.get("evidence_total",0.0)+evidence
        if score>s.get("attention_score",0): s["attention_score"]=score; s["management_attention"]=attention
        for ck,cv in [("_context_deliverable_types",d.get("deliverable_type") or ""),("_context_responsible_employees",d.get("responsible_employee") or ""),("_context_review_responsibles",d.get("review_responsible") or ""),("_context_statuses",state),("_context_monitoring_statuses",mon),("_context_attachment_statuses",", ".join(astates))]:
            parts=[]
            for x in str(s.get(ck) or "").split(","):
                if x.strip() and x.strip() not in parts: parts.append(x.strip())
            for x in str(cv or "").split(","):
                if x.strip() and x.strip() not in parts: parts.append(x.strip())
            s[ck]=", ".join(parts)

    for pn in pnames:
        if pn not in summaries:
            p=pmap.get(pn); summaries[pn]={"project":pn,"project_name":p.get("project_name") or pn,"stage":p.get("custom_project_stage") or p.get("status") or "","project_manager":p.get("custom_project_manager") or "","donors":", ".join(donors.get(pn,[])),"partners":", ".join(partners.get(pn,[])),"required_deliverables":0,"approved_deliverables":0,"waived_deliverables":0,"pending_deliverables":0,"due_soon_deliverables":0,"overdue_deliverables":0,"revision_deliverables":0,"rejected_deliverables":0,"missing_evidence":0,"quality_issues":1,"compliance_rate":0.0,"on_time_rate":0.0,"evidence_completeness":0.0,"attention_score":60,"management_attention":"Review Required","quality_flags":"No Compliance Deliverables Recorded","_context_projects":pn,"_context_project_managers":p.get("custom_project_manager") or "","_context_stages":p.get("custom_project_stage") or p.get("status") or "","_context_donors":", ".join(donors.get(pn,[])),"_context_partners":", ".join(partners.get(pn,[])),"_context_deliverable_types":"","_context_responsible_employees":"","_context_review_responsibles":"","_context_statuses":"","_context_monitoring_statuses":"","_context_attachment_statuses":""}

    execrows=[]
    for pn in summaries:
        s=summaries.get(pn); total=s.get("required_deliverables",0); compliant=s.get("approved_deliverables",0)+s.get("waived_deliverables",0); submitted=s.get("submitted_count",0)
        s["compliance_rate"]=round(float(compliant)*100.0/float(total),2) if total else 0.0
        s["on_time_rate"]=round(float(s.get("on_time_count",0))*100.0/float(submitted),2) if submitted else 0.0
        s["evidence_completeness"]=round(float(s.get("evidence_total",0.0))/float(s.get("evidence_count",1)),2) if s.get("evidence_count",0) else 0.0
        execrows.append(s)

    filtered=[]
    for r in rows:
        keep=True
        if view=="Upcoming and Due Soon": keep=r.get("due_soon_flag")==1 or (r.get("days_to_due",0)>=0 and r.get("pending_flag")==1)
        elif view=="Overdue and Escalated": keep=r.get("overdue_flag")==1 or r.get("revision_flag")==1 or r.get("rejected_flag")==1 or r.get("missing_mandatory",0)>0
        elif view=="Evidence Completeness": keep=r.get("required_attachments",0)>0 or r.get("missing_mandatory",0)>0
        elif view=="Review and Approval Workflow": keep=bool(r.get("submission_date")) or r.get("status") in ["Under Internal Review","Ready for Submission","Awaiting Response","Revision Required","Approved","Waived","Rejected"]
        elif view=="Data Quality and Control Gaps": keep=r.get("quality_issue_count",0)>0
        if int(filters.get("due_soon_only") or 0)==1 and r.get("due_soon_flag")!=1: keep=False
        if int(filters.get("overdue_only") or 0)==1 and r.get("overdue_flag")!=1: keep=False
        if int(filters.get("missing_evidence_only") or 0)==1 and r.get("missing_mandatory",0)<1: keep=False
        if int(filters.get("rejected_revision_only") or 0)==1 and r.get("rejected_flag")!=1 and r.get("revision_flag")!=1: keep=False
        if int(filters.get("quality_exceptions_only") or 0)==1 and r.get("quality_issue_count",0)<1: keep=False
        if keep: filtered.append(r)
    rows=filtered

    # Safe insertion ordering: highest attention, then nearest due date.
    ordered=[]
    for r in rows:
        pos=0; inserted=False; rk=(0-int(r.get("attention_score") or 0),str(r.get("submission_due_date") or "9999-12-31"),str(r.get("project") or ""))
        for e in ordered:
            ek=(0-int(e.get("attention_score") or 0),str(e.get("submission_due_date") or "9999-12-31"),str(e.get("project") or ""))
            if rk<ek: ordered.insert(pos,r); inserted=True; break
            pos=pos+1
        if not inserted: ordered.append(r)
    rows=ordered

    exec_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":150},{"label":_("Project Name"),"fieldname":"project_name","fieldtype":"Data","width":220},{"label":_("Stage"),"fieldname":"stage","fieldtype":"Data","width":125},{"label":_("Project Manager"),"fieldname":"project_manager","fieldtype":"Link","options":"Employee","width":145},{"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":175},{"label":_("Required"),"fieldname":"required_deliverables","fieldtype":"Int","width":85},{"label":_("Approved"),"fieldname":"approved_deliverables","fieldtype":"Int","width":85},{"label":_("Pending"),"fieldname":"pending_deliverables","fieldtype":"Int","width":85},{"label":_("Due Soon"),"fieldname":"due_soon_deliverables","fieldtype":"Int","width":85},{"label":_("Overdue"),"fieldname":"overdue_deliverables","fieldtype":"Int","width":85},{"label":_("Revision"),"fieldname":"revision_deliverables","fieldtype":"Int","width":85},{"label":_("Missing Evidence"),"fieldname":"missing_evidence","fieldtype":"Int","width":110},{"label":_("Compliance %"),"fieldname":"compliance_rate","fieldtype":"Percent","width":105},{"label":_("On-Time %"),"fieldname":"on_time_rate","fieldtype":"Percent","width":100},{"label":_("Evidence %"),"fieldname":"evidence_completeness","fieldtype":"Percent","width":100},{"label":_("Quality Issues"),"fieldname":"quality_issues","fieldtype":"Int","width":100},{"label":_("Attention"),"fieldname":"management_attention","fieldtype":"Data","width":140}]
    detail_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":145},{"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":165},{"label":_("Deliverable"),"fieldname":"deliverable","fieldtype":"Link","options":"Project Compliance Deliverable","width":175},{"label":_("Code"),"fieldname":"deliverable_code","fieldtype":"Data","width":85},{"label":_("Title"),"fieldname":"deliverable_title","fieldtype":"Data","width":220},{"label":_("Type"),"fieldname":"deliverable_type","fieldtype":"Data","width":145},{"label":_("Status"),"fieldname":"status","fieldtype":"Data","width":130},{"label":_("Monitoring"),"fieldname":"monitoring_status","fieldtype":"Data","width":120},{"label":_("Responsible"),"fieldname":"responsible_employee","fieldtype":"Link","options":"Employee","width":140},{"label":_("Reviewer"),"fieldname":"review_responsible","fieldtype":"Link","options":"Employee","width":140},{"label":_("Review Due"),"fieldname":"internal_review_due_date","fieldtype":"Date","width":110},{"label":_("Submission Due"),"fieldname":"submission_due_date","fieldtype":"Date","width":115},{"label":_("Submitted"),"fieldname":"submission_date","fieldtype":"Date","width":105},{"label":_("Approved On"),"fieldname":"approval_date","fieldtype":"Date","width":105},{"label":_("Days"),"fieldname":"monitoring_days","fieldtype":"Int","width":70},{"label":_("Required Evidence"),"fieldname":"required_attachments","fieldtype":"Int","width":110},{"label":_("Provided"),"fieldname":"provided_attachments","fieldtype":"Int","width":80},{"label":_("Accepted"),"fieldname":"accepted_attachments","fieldtype":"Int","width":80},{"label":_("Missing Mandatory"),"fieldname":"missing_mandatory","fieldtype":"Int","width":115},{"label":_("Evidence %"),"fieldname":"evidence_completeness","fieldtype":"Percent","width":95},{"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":250},{"label":_("Attention"),"fieldname":"management_attention","fieldtype":"Data","width":135}]
    if view=="Evidence Completeness": detail_cols=[{"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":145},{"label":_("Deliverable"),"fieldname":"deliverable","fieldtype":"Link","options":"Project Compliance Deliverable","width":175},{"label":_("Title"),"fieldname":"deliverable_title","fieldtype":"Data","width":230},{"label":_("Required"),"fieldname":"required_attachments","fieldtype":"Int","width":85},{"label":_("Mandatory"),"fieldname":"mandatory_attachments","fieldtype":"Int","width":85},{"label":_("Provided"),"fieldname":"provided_attachments","fieldtype":"Int","width":85},{"label":_("Accepted"),"fieldname":"accepted_attachments","fieldtype":"Int","width":85},{"label":_("Missing Mandatory"),"fieldname":"missing_mandatory","fieldtype":"Int","width":115},{"label":_("Evidence %"),"fieldname":"evidence_completeness","fieldtype":"Percent","width":100},{"label":_("Statuses"),"fieldname":"attachment_statuses","fieldtype":"Data","width":210},{"label":_("Types"),"fieldname":"attachment_types","fieldtype":"Data","width":220},{"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":250}]
    if view=="Full": detail_cols=detail_cols+[{"label":_("Partners"),"fieldname":"partners","fieldtype":"Data","width":165},{"label":_("Responsible Department"),"fieldname":"responsible_department","fieldtype":"Link","options":"Department","width":145},{"label":_("Review Department"),"fieldname":"review_department","fieldtype":"Link","options":"Department","width":145},{"label":_("Reporting From"),"fieldname":"reporting_period_start","fieldtype":"Date","width":105},{"label":_("Reporting To"),"fieldname":"reporting_period_end","fieldtype":"Date","width":105},{"label":_("Description"),"fieldname":"description","fieldtype":"Data","width":240},{"label":_("Instructions"),"fieldname":"special_instructions","fieldtype":"Data","width":220},{"label":_("Monitoring Message"),"fieldname":"monitoring_message","fieldtype":"Data","width":240}]

    if view in ["Executive Assurance","Donor Compliance"]: data_rows=execrows; columns=exec_cols
    else: data_rows=rows; columns=detail_cols

    projects_visible=[]
    for r in data_rows:
        if r.get("project") and r.get("project") not in projects_visible: projects_visible.append(r.get("project"))
    required=len(rows); approved=0; pending=0; due_soon=0; overdue=0; revision=0; rejected=0; missing=0; quality=0; submitted=0; ontime=0
    for r in rows:
        approved=approved+int(r.get("approved_flag") or 0); pending=pending+int(r.get("pending_flag") or 0); due_soon=due_soon+int(r.get("due_soon_flag") or 0); overdue=overdue+int(r.get("overdue_flag") or 0); revision=revision+int(r.get("revision_flag") or 0); rejected=rejected+int(r.get("rejected_flag") or 0); missing=missing+int(r.get("missing_mandatory") or 0); quality=quality+int(r.get("quality_issue_count") or 0)
        if r.get("submission_date"): submitted=submitted+1; ontime=ontime+int(r.get("submitted_on_time") or 0)
    approval_rate=round(float(approved)*100.0/float(required),2) if required else 0.0; ontime_rate=round(float(ontime)*100.0/float(submitted),2) if submitted else 0.0
    report_summary=[{"value":len(projects_visible),"label":_("Projects"),"datatype":"Int","indicator":"blue"},{"value":required,"label":_("Deliverables"),"datatype":"Int","indicator":"blue"},{"value":approved,"label":_("Approved"),"datatype":"Int","indicator":"green"},{"value":pending,"label":_("Pending"),"datatype":"Int","indicator":"orange"},{"value":due_soon,"label":_("Due Soon"),"datatype":"Int","indicator":"orange"},{"value":overdue,"label":_("Overdue"),"datatype":"Int","indicator":"red"},{"value":revision+rejected,"label":_("Revision / Rejected"),"datatype":"Int","indicator":"red"},{"value":missing,"label":_("Missing Mandatory Evidence"),"datatype":"Int","indicator":"red"},{"value":approval_rate,"label":_("Approval Rate %"),"datatype":"Percent","indicator":"green" if approval_rate>=90 else "orange"},{"value":ontime_rate,"label":_("On-Time %"),"datatype":"Percent","indicator":"green" if ontime_rate>=90 else "orange"},{"value":quality,"label":_("Quality Exceptions"),"datatype":"Int","indicator":"red" if quality else "green"}]
    chart={"data":{"labels":[_("Approved"),_("Pending"),_("Due Soon"),_("Overdue"),_("Revision"),_("Rejected")],"datasets":[{"name":_("Deliverables"),"values":[approved,pending,due_soon,overdue,revision,rejected]}]},"type":"bar","height":260,"colors":["#2F80ED"]}
    message=_("Uses the deployed workflow, monitoring fields and attachment requirements. Approved deliverables require accepted mandatory evidence. Donor filtering is project-level unless the deployed deliverable schema has a direct donor link.")
    data=(columns,data_rows,message,chart,report_summary,1)
    return finalize_report_result(data or ([], []))
