"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Project Beneficiary Reach and Disaggregation v1.3

    filters = filters or {}
    view = filters.get("view") or "Executive Reach"
    projects_filter = filters.get("projects") or []
    statuses_filter = filters.get("plan_statuses") or []
    tracking_filter = filters.get("tracking_modes") or []
    quality_filter = filters.get("data_quality") or []
    reach_filter = filters.get("reach_types") or []
    units_filter = filters.get("primary_units") or []
    governorates_filter = filters.get("governorates") or []
    districts_filter = filters.get("districts") or []
    sectors_filter = filters.get("sectors") or []
    partners_filter = filters.get("implementing_partners") or []
    donors_filter = filters.get("donors") or []
    from_date = filters.get("from_date")
    to_date = filters.get("to_date")
    below_target_only = int(filters.get("below_target_only") or 0)
    missing_updates_only = int(filters.get("missing_updates_only") or 0)
    quality_issues_only = int(filters.get("quality_issues_only") or 0)
    include_drafts = int(filters.get("include_drafts") or 0)
    include_cancelled = int(filters.get("include_cancelled") or 0)

    # Bootstrap contextual dimensions from Projects, even before a Beneficiary Plan exists.
    project_meta = frappe.get_meta("Project")
    eligible_project_filters = {}
    if project_meta.has_field("custom_beneficiary_tracking_required"):
        eligible_project_filters["custom_beneficiary_tracking_required"] = 1
    if project_meta.has_field("custom_beneficiary_tracking_mode"):
        eligible_project_filters["custom_beneficiary_tracking_mode"] = ["!=", "Not Applicable"]
    if projects_filter:
        eligible_project_filters["name"] = ["in", projects_filter]
    eligible_project_fields = ["name","project_name","company","expected_start_date","expected_end_date"]
    for fn in ["custom_project_stage","custom_calculated_project_health","custom_project_manager","custom_beneficiary_tracking_required","custom_beneficiary_tracking_mode"]:
        if project_meta.has_field(fn): eligible_project_fields.append(fn)
    eligible_projects = frappe.get_list("Project", filters=eligible_project_filters, fields=eligible_project_fields, order_by="project_name asc", limit_page_length=0)
    eligible_project_names = []
    eligible_project_map = {}
    for ep in eligible_projects:
        eligible_project_names.append(ep.name)
        eligible_project_map[ep.name] = ep

    # Existing plans remain reportable for readable projects even when
    # beneficiary tracking is no longer required. Eligibility only controls
    # bootstrapping projects without a plan; it is not an authorization rule.
    project_scope_filters = {"name": ["in", projects_filter]} if projects_filter else {}
    readable_projects = frappe.get_list("Project", filters=project_scope_filters,
                                        pluck="name", limit_page_length=0)
    states = [1]
    if include_drafts:
        states.append(0)
    if include_cancelled:
        states.append(2)
    plan_filters = [
        ["Project Beneficiary Plan", "docstatus", "in", states],
        ["Project Beneficiary Plan", "project", "in", readable_projects],
    ]
    if statuses_filter:
        plan_filters.append(["Project Beneficiary Plan", "status", "in", statuses_filter])
    if tracking_filter:
        plan_filters.append(["Project Beneficiary Plan", "tracking_mode", "in", tracking_filter])

    plans = frappe.get_list(
        "Project Beneficiary Plan",
        filters=plan_filters,
        fields=["name","project","project_name","tracking_mode","status","docstatus",
                "planned_individuals_total","actual_individuals_total","individual_achievement_total",
                "planned_households_total","actual_households_total","household_achievement_total",
                "planned_pwd_total","actual_pwd_total","actual_update_frequency","last_actual_update",
                "actuals_finalized","actuals_finalized_on","actuals_finalized_by","modified","remarks"],
        order_by="project asc, modified desc",
        limit_page_length=0
    ) if readable_projects else []

    plan_by_project, active_counts = _current_plans(plans)

    project_names = []
    for project_name in eligible_project_names:
        if project_name not in project_names: project_names.append(project_name)
    for project_name in plan_by_project:
        if project_name not in project_names: project_names.append(project_name)

    # Context dimensions are derived only from records linked to the selected report projects.
    project_donors = {}
    project_donor_values = {}
    project_sector_values = {}
    project_partner_values = {}
    if project_names:
        funding_rows = frappe.get_all("Project Funding Source", filters={"parent":["in",project_names],"parenttype":"Project"}, fields=["parent","donor","is_primary_donor"], limit_page_length=0)
        for x in funding_rows:
            if not project_donor_values.get(x.parent): project_donor_values[x.parent] = []
            if x.donor and x.donor not in project_donor_values[x.parent]: project_donor_values[x.parent].append(x.donor)
        sector_rows = frappe.get_all("Project Sector", filters={"parent":["in",project_names],"parenttype":"Project"}, fields=["name","parent","sector"], limit_page_length=0)
        for x in sector_rows:
            if not project_sector_values.get(x.parent): project_sector_values[x.parent] = []
            if x.sector and x.sector not in project_sector_values[x.parent]: project_sector_values[x.parent].append(x.sector)
        partner_rows = frappe.get_all("Project Partner", filters={"parent":["in",project_names],"parenttype":"Project"}, fields=["parent","partner"], limit_page_length=0)
        for x in partner_rows:
            if not project_partner_values.get(x.parent): project_partner_values[x.parent] = []
            if x.partner and x.partner not in project_partner_values[x.parent]: project_partner_values[x.parent].append(x.partner)

    project_governorate_context = {}
    project_district_context = {}
    if project_names:
        location_rows = frappe.get_all("Project Geographic Location", filters={"parent":["in",project_names],"parenttype":"Project"}, fields=["parent","governorate","district"], limit_page_length=0)
        for x in location_rows:
            if not project_governorate_context.get(x.parent): project_governorate_context[x.parent] = []
            if not project_district_context.get(x.parent): project_district_context[x.parent] = []
            if x.governorate and x.governorate not in project_governorate_context[x.parent]: project_governorate_context[x.parent].append(x.governorate)
            if x.district and x.district not in project_district_context[x.parent]: project_district_context[x.parent].append(x.district)

    # Donor, sector, partner and project-location filters work before a Beneficiary Plan exists.
    if donors_filter or sectors_filter or partners_filter or governorates_filter or districts_filter:
        allowed_projects = []
        for project_name in project_names:
            donor_ok = not donors_filter
            sector_ok = not sectors_filter
            partner_ok = not partners_filter
            governorate_ok = not governorates_filter
            district_ok = not districts_filter
            if donors_filter:
                for value in project_donor_values.get(project_name) or []:
                    if value in donors_filter: donor_ok = True
            if sectors_filter:
                for value in project_sector_values.get(project_name) or []:
                    if value in sectors_filter: sector_ok = True
            if partners_filter:
                for value in project_partner_values.get(project_name) or []:
                    if value in partners_filter: partner_ok = True
            if governorates_filter:
                for value in project_governorate_context.get(project_name) or []:
                    if value in governorates_filter: governorate_ok = True
            if districts_filter:
                for value in project_district_context.get(project_name) or []:
                    if value in districts_filter: district_ok = True
            if donor_ok and sector_ok and partner_ok and governorate_ok and district_ok: allowed_projects.append(project_name)
        filtered_plan_map = {}
        for project_name in allowed_projects:
            if plan_by_project.get(project_name): filtered_plan_map[project_name] = plan_by_project[project_name]
        plan_by_project = filtered_plan_map
        project_names = allowed_projects

    project_map = {}
    for project_name in eligible_project_map:
        project_map[project_name] = eligible_project_map[project_name]
    project_meta = frappe.get_meta("Project")
    project_fields = ["name","project_name","company","expected_start_date","expected_end_date"]
    for fn in ["custom_project_stage","custom_calculated_project_health","custom_project_manager",
               "custom_beneficiary_tracking_required","custom_beneficiary_tracking_mode"]:
        if project_meta.has_field(fn):
            project_fields.append(fn)
    if project_names:
        project_rows = frappe.get_list("Project", filters={"name":["in",project_names]}, fields=project_fields, limit_page_length=0)
        for p in project_rows:
            project_map[p.name] = p

    # Child rows belong to submitted plans; cancelled parents are already excluded.
    breakdown_rows = []
    plan_names = []
    for project_name in project_names:
        if project_name in plan_by_project:
            plan_names.append(plan_by_project[project_name].name)
    if plan_names:
        breakdown_filters = [["Beneficiary Breakdown","parent","in",plan_names],
                             ["Beneficiary Breakdown","parenttype","=","Project Beneficiary Plan"],
                             ["Beneficiary Breakdown","parentfield","=","beneficiary_breakdown"]]
        if quality_filter:
            breakdown_filters.append(["Beneficiary Breakdown","data_quality","in",quality_filter])
        if reach_filter:
            breakdown_filters.append(["Beneficiary Breakdown","reach_type","in",reach_filter])
        if units_filter:
            breakdown_filters.append(["Beneficiary Breakdown","primary_unit","in",units_filter])
        if governorates_filter:
            breakdown_filters.append(["Beneficiary Breakdown","governorate","in",governorates_filter])
        if districts_filter:
            breakdown_filters.append(["Beneficiary Breakdown","district","in",districts_filter])
        if partners_filter:
            breakdown_filters.append(["Beneficiary Breakdown","implementing_partner","in",partners_filter])
        if from_date:
            breakdown_filters.append(["Beneficiary Breakdown","period_to",">=",from_date])
        if to_date:
            breakdown_filters.append(["Beneficiary Breakdown","period_from","<=",to_date])
        breakdown_rows = frappe.get_all(
            "Beneficiary Breakdown", filters=breakdown_filters,
            fields=["name","parent","idx","row_code","project_objective","project_result","project_indicator",
                    "project_activity","sector","sub_sector","implementing_partner","geographic_location",
                    "governorate","district","period_from","period_to","reporting_period","activity_status",
                    "tracking_method","reach_type","counting_method","primary_unit","other_unit_label",
                    "household_relationship","data_quality","data_source","displacement_status","population_group",
                    "disaggregation_level","beneficiary_category","planned_women","planned_men","planned_girls",
                    "planned_boys","planned_individuals","planned_households","planned_other_units","planned_pwd",
                    "planned_female_headed_hh","planned_older_persons","actual_women","actual_men","actual_girls",
                    "actual_boys","actual_individuals","actual_households","actual_other_units","actual_pwd",
                    "actual_female_headed_hh","actual_older_persons","individual_variance","individual_achievement",
                    "household_variance","household_achievement","reconciliation_variance","variance_explanation","notes"],
            order_by="parent asc, period_from asc, idx asc", limit_page_length=0
        )

    plan_name_map = {}
    for project_name in plan_by_project:
        plan_name_map[plan_by_project[project_name].name] = project_name

    project_governorate_values = {}
    project_district_values = {}
    for r in breakdown_rows:
        project_name = plan_name_map.get(r.parent) or ""
        if project_name:
            if not project_governorate_values.get(project_name): project_governorate_values[project_name] = []
            if not project_district_values.get(project_name): project_district_values[project_name] = []
            if r.governorate and r.governorate not in project_governorate_values[project_name]: project_governorate_values[project_name].append(r.governorate)
            if r.district and r.district not in project_district_values[project_name]: project_district_values[project_name].append(r.district)

    sector_name_map = {}
    sector_link_ids = []
    for r in breakdown_rows:
        if r.sector and r.sector not in sector_link_ids: sector_link_ids.append(r.sector)
    if sector_link_ids:
        for x in frappe.get_all("Project Sector", filters={"name":["in",sector_link_ids],"parent":["in",project_names],"parenttype":"Project"}, fields=["name","sector"], limit_page_length=0):
            sector_name_map[x.name] = x.sector or x.name
    if sectors_filter:
        filtered_breakdown = []
        for r in breakdown_rows:
            if sector_name_map.get(r.sector) in sectors_filter: filtered_breakdown.append(r)
        breakdown_rows = filtered_breakdown

    # Descriptive titles.
    result_titles = {}
    result_ids = []
    activity_titles = {}
    activity_ids = []
    indicator_titles = {}
    indicator_ids = []
    for r in breakdown_rows:
        if r.project_result and r.project_result not in result_ids: result_ids.append(r.project_result)
        if r.project_activity and r.project_activity not in activity_ids: activity_ids.append(r.project_activity)
        if r.project_indicator and r.project_indicator not in indicator_ids: indicator_ids.append(r.project_indicator)
    if result_ids:
        for x in frappe.get_list("Project Result", filters={"name":["in",result_ids]}, fields=["name","result_code","result_statement"], limit_page_length=0):
            result_titles[x.name] = ((x.result_code or "") + " - " + (x.result_statement or x.name)).strip(" -")
    if activity_ids:
        for x in frappe.get_list("Project Workplan Activity", filters={"name":["in",activity_ids]}, fields=["name","activity_code","activity_name"], limit_page_length=0):
            activity_titles[x.name] = ((x.activity_code or "") + " - " + (x.activity_name or x.name)).strip(" -")
    if indicator_ids:
        for x in frappe.get_list("Project Indicator", filters={"name":["in",indicator_ids]}, fields=["name","indicator_code","indicator_name"], limit_page_length=0):
            indicator_titles[x.name] = ((x.indicator_code or "") + " - " + (x.indicator_name or x.name)).strip(" -")

    # Validate detail rows and prepare per-plan totals from the same filtered detail set.
    detail_totals = {}
    detail_quality = {}
    seen_keys = []
    detail_data = []
    for r in breakdown_rows:
        project_name = plan_name_map.get(r.parent) or ""
        pi = int(r.planned_individuals or 0)
        ai = int(r.actual_individuals or 0)
        ph = int(r.planned_households or 0)
        ah = int(r.actual_households or 0)
        ppwd = int(r.planned_pwd or 0)
        apwd = int(r.actual_pwd or 0)
        calc_pi = int(r.planned_women or 0)+int(r.planned_men or 0)+int(r.planned_girls or 0)+int(r.planned_boys or 0)
        calc_ai = int(r.actual_women or 0)+int(r.actual_men or 0)+int(r.actual_girls or 0)+int(r.actual_boys or 0)
        flags = []
        key = "::".join([str(r.parent or ""),str(r.row_code or "")])
        if key in seen_keys: flags.append("Duplicate Row Code")
        else: seen_keys.append(key)
        if pi != calc_pi or ai != calc_ai: flags.append("Sex/Age Reconciliation")
        if int(r.reconciliation_variance or 0) != 0: flags.append("Reconciliation Variance")
        if ppwd > pi and pi > 0: flags.append("Planned PWD Exceeds Individuals")
        if apwd > ai and ai > 0: flags.append("Actual PWD Exceeds Individuals")
        if ai > 0 and not r.data_source: flags.append("Missing Data Source")
        if ai > 0 and r.data_quality in ["Not Yet Available","Projected"]: flags.append("Actual with Weak Quality")
        if r.counting_method != "Unique Persons" and ai > 0: flags.append("Not Unique Persons")
        if r.reach_type == "Indirect" and r.counting_method == "Unique Persons": flags.append("Review Indirect Unique Count")
        if r.primary_unit == "Other" and not r.other_unit_label: flags.append("Missing Other Unit Label")
        if r.period_from and r.period_to and str(r.period_from) > str(r.period_to): flags.append("Invalid Period")
        quality_status = "Issue" if flags else (r.data_quality or "Not Yet Available")
        detail_quality[r.name] = {"status":quality_status,"flags":", ".join(flags)}
        if not detail_totals.get(r.parent):
            detail_totals[r.parent] = {"pi":0,"ai":0,"ph":0,"ah":0,"ppwd":0,"apwd":0,"issues":0}
        t = detail_totals[r.parent]
        t["pi"] = t.get("pi",0)+pi; t["ai"] = t.get("ai",0)+ai
        t["ph"] = t.get("ph",0)+ph; t["ah"] = t.get("ah",0)+ah
        t["ppwd"] = t.get("ppwd",0)+ppwd; t["apwd"] = t.get("apwd",0)+apwd
        if flags: t["issues"] = t.get("issues",0)+1
        row = {"project":project_name,"plan":r.parent,"row_code":r.row_code,"project_result":r.project_result,
               "result_title":result_titles.get(r.project_result) or r.project_result or "",
               "project_indicator":r.project_indicator,"indicator_title":indicator_titles.get(r.project_indicator) or r.project_indicator or "",
               "project_activity":r.project_activity,"activity_title":activity_titles.get(r.project_activity) or r.project_activity or "",
               "sector":sector_name_map.get(r.sector) or r.sector,"sub_sector":r.sub_sector,"implementing_partner":r.implementing_partner,
               "donors":", ".join(project_donor_values.get(project_name) or []),
               "geographic_location":r.geographic_location,"governorate":r.governorate,"district":r.district,
               "period_from":r.period_from,"period_to":r.period_to,"reporting_period":r.reporting_period,
               "activity_status":r.activity_status,"tracking_method":r.tracking_method,"reach_type":r.reach_type,
               "counting_method":r.counting_method,"primary_unit":r.primary_unit,"other_unit_label":r.other_unit_label,
               "household_relationship":r.household_relationship,"data_quality":r.data_quality,"data_source":r.data_source,
               "displacement_status":r.displacement_status,"population_group":r.population_group,
               "beneficiary_category":r.beneficiary_category,"disaggregation_level":r.disaggregation_level,
               "planned_women":r.planned_women,"planned_men":r.planned_men,"planned_girls":r.planned_girls,"planned_boys":r.planned_boys,
               "planned_individuals":pi,"planned_households":ph,"planned_other_units":r.planned_other_units,"planned_pwd":ppwd,
               "planned_female_headed_hh":r.planned_female_headed_hh,"planned_older_persons":r.planned_older_persons,
               "actual_women":r.actual_women,"actual_men":r.actual_men,"actual_girls":r.actual_girls,"actual_boys":r.actual_boys,
               "actual_individuals":ai,"actual_households":ah,"actual_other_units":r.actual_other_units,"actual_pwd":apwd,
               "actual_female_headed_hh":r.actual_female_headed_hh,"actual_older_persons":r.actual_older_persons,
               "individual_variance":ai-pi,"individual_achievement":(float(ai)*100.0/float(pi)) if pi>0 else 0,
               "household_variance":ah-ph,"household_achievement":(float(ah)*100.0/float(ph)) if ph>0 else 0,
               "variance_explanation":r.variance_explanation,"notes":r.notes,"data_quality_status":quality_status,
               "quality_flags":", ".join(flags)}
        detail_data.append(row)

    # Add context-only rows for beneficiary-tracked Projects without a submitted/current Plan.
    # These rows make contextual filter options available before beneficiary records are created.
    for project_name in project_names:
        if plan_by_project.get(project_name):
            continue
        context_row = {
            "project":project_name,"project_name":(project_map.get(project_name) or {}).get("project_name") or project_name,
            "plan":"","row_code":"","reporting_period":"","period_from":None,"period_to":None,
            "sector":", ".join(project_sector_values.get(project_name) or []),
            "donors":", ".join(project_donor_values.get(project_name) or []),
            "implementing_partner":", ".join(project_partner_values.get(project_name) or []),
            "governorate":", ".join(project_governorate_context.get(project_name) or []),
            "district":", ".join(project_district_context.get(project_name) or []),
            "planned_individuals":0,"actual_individuals":0,"individual_achievement":0,
            "planned_households":0,"actual_households":0,"household_achievement":0,
            "data_quality":"Not Yet Available","data_quality_status":"Not Planned",
            "quality_flags":"Beneficiary Plan Not Available","reach_status":"Not Planned",
            "beneficiary_attention":"Review Required"
        }
        detail_data.append(context_row)

    # Executive rows use authoritative submitted-plan totals unless a detail dimension/date filter is active.
    # In that case, totals are recalculated from the matching Breakdown rows so filtering is numerically meaningful.
    detail_scope_active = bool(governorates_filter or districts_filter or sectors_filter or partners_filter or quality_filter or reach_filter or units_filter or from_date or to_date)
    executive_data = []
    for project_name in plan_by_project:
        p = plan_by_project[project_name]
        pr = project_map.get(project_name) or {}
        t = detail_totals.get(p.name) or {"pi":0,"ai":0,"ph":0,"ah":0,"ppwd":0,"apwd":0,"issues":0}
        if detail_scope_active:
            pi = int(t.get("pi",0)); ai = int(t.get("ai",0))
            ph = int(t.get("ph",0)); ah = int(t.get("ah",0))
            ppwd = int(t.get("ppwd",0)); apwd = int(t.get("apwd",0))
        else:
            pi = int(p.planned_individuals_total or 0); ai = int(p.actual_individuals_total or 0)
            ph = int(p.planned_households_total or 0); ah = int(p.actual_households_total or 0)
            ppwd = int(p.planned_pwd_total or 0); apwd = int(p.actual_pwd_total or 0)
        flags = []
        if active_counts.get(project_name,0)>1: flags.append("Multiple Active Plans")
        if not detail_scope_active and (pi != t.get("pi",0) or ai != t.get("ai",0) or ph != t.get("ph",0) or ah != t.get("ah",0)): flags.append("Plan/Detail Reconciliation")
        if ai>0 and not p.last_actual_update: flags.append("Missing Actual Update Date")
        if int(p.actuals_finalized or 0)==1 and (not p.actuals_finalized_on or not p.actuals_finalized_by): flags.append("Incomplete Finalization Audit")
        if p.status=="Actuals Finalized" and int(p.actuals_finalized or 0)!=1: flags.append("Finalization Status Mismatch")
        if t.get("issues",0)>0: flags.append(str(t.get("issues",0))+" Detail Quality Issue(s)")
        achievement = float(ai)*100.0/float(pi) if pi>0 else 0
        reach_status = "Not Planned"
        if pi>0:
            if ai==0: reach_status="Not Reported"
            elif achievement<90: reach_status="Below Target"
            elif achievement<100: reach_status="On Track"
            elif achievement<=110: reach_status="Target Achieved"
            else: reach_status="Exceeded Target"
        attention = "Review Required" if flags or reach_status in ["Not Planned","Not Reported","Below Target","Exceeded Target"] else "No Immediate Issue"
        row = {"project":project_name,"project_name":p.project_name,"project_stage":pr.get("custom_project_stage") or "",
               "project_health":pr.get("custom_calculated_project_health") or "","project_manager":pr.get("custom_project_manager") or "",
               "plan":p.name,"plan_status":p.status,"docstatus":p.docstatus,"tracking_mode":p.tracking_mode,
               "donors":", ".join(project_donor_values.get(project_name) or []),
               "sectors":", ".join(project_sector_values.get(project_name) or []),
               "implementing_partners":", ".join(project_partner_values.get(project_name) or []),
               "governorate":", ".join(project_governorate_values.get(project_name) or []),
               "district":", ".join(project_district_values.get(project_name) or []),
               "planned_individuals":pi,"actual_individuals":ai,"individual_variance":ai-pi,"individual_achievement":achievement,
               "planned_households":ph,"actual_households":ah,"household_variance":ah-ph,
               "household_achievement":(float(ah)*100.0/float(ph)) if ph>0 else 0,
               "planned_pwd":ppwd,"actual_pwd":apwd,"pwd_achievement":(float(apwd)*100.0/float(ppwd)) if ppwd>0 else 0,
               "actual_update_frequency":p.actual_update_frequency,"last_actual_update":p.last_actual_update,
               "actuals_finalized":p.actuals_finalized,"actuals_finalized_on":p.actuals_finalized_on,
               "reach_status":reach_status,"data_quality_status":"Issue" if flags else "Valid",
               "quality_flags":", ".join(flags),"beneficiary_attention":attention,"remarks":p.remarks}
        if detail_scope_active and not detail_totals.get(p.name): continue
        if below_target_only and reach_status!="Below Target": continue
        if missing_updates_only and p.last_actual_update: continue
        if quality_issues_only and not flags: continue
        executive_data.append(row)

    # Ensure Executive Reach also lists tracked Projects with no Beneficiary Plan.
    for project_name in project_names:
        if plan_by_project.get(project_name):
            continue
        pr = project_map.get(project_name) or {}
        executive_data.append({
            "project":project_name,"project_name":pr.get("project_name") or project_name,
            "project_stage":pr.get("custom_project_stage") or "","project_health":pr.get("custom_calculated_project_health") or "",
            "project_manager":pr.get("custom_project_manager") or "","plan":"","plan_status":"Not Planned",
            "tracking_mode":pr.get("custom_beneficiary_tracking_mode") or "",
            "donors":", ".join(project_donor_values.get(project_name) or []),
            "sectors":", ".join(project_sector_values.get(project_name) or []),
            "implementing_partners":", ".join(project_partner_values.get(project_name) or []),
            "governorate":", ".join(project_governorate_context.get(project_name) or []),
            "district":", ".join(project_district_context.get(project_name) or []),
            "planned_individuals":0,"actual_individuals":0,"individual_variance":0,"individual_achievement":0,
            "planned_households":0,"actual_households":0,"household_variance":0,"household_achievement":0,
            "planned_pwd":0,"actual_pwd":0,"pwd_achievement":0,"actual_update_frequency":"","last_actual_update":None,
            "actuals_finalized":0,"reach_status":"Not Planned","data_quality_status":"Not Planned",
            "quality_flags":"Beneficiary Plan Not Available","beneficiary_attention":"Review Required"
        })

    # Select columns and rows by view.
    base_exec = [
     {"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":150},
     {"label":_("Project Name"),"fieldname":"project_name","fieldtype":"Data","width":220},
     {"label":_("Stage"),"fieldname":"project_stage","fieldtype":"Data","width":130},
     {"label":_("Plan"),"fieldname":"plan","fieldtype":"Link","options":"Project Beneficiary Plan","width":170},
     {"label":_("Plan Status"),"fieldname":"plan_status","fieldtype":"Data","width":130},
     {"label":_("Tracking Mode"),"fieldname":"tracking_mode","fieldtype":"Data","width":130},
     {"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":180},
     {"label":_("Sectors"),"fieldname":"sectors","fieldtype":"Data","width":160},
     {"label":_("Partners"),"fieldname":"implementing_partners","fieldtype":"Data","width":170},
     {"label":_("Governorates"),"fieldname":"governorate","fieldtype":"Data","width":150},
     {"label":_("Districts"),"fieldname":"district","fieldtype":"Data","width":160},
     {"label":_("Planned Individuals"),"fieldname":"planned_individuals","fieldtype":"Int","width":130},
     {"label":_("Actual Individuals"),"fieldname":"actual_individuals","fieldtype":"Int","width":125},
     {"label":_("Reach %"),"fieldname":"individual_achievement","fieldtype":"Percent","width":90},
     {"label":_("Variance"),"fieldname":"individual_variance","fieldtype":"Int","width":90},
     {"label":_("Planned Households"),"fieldname":"planned_households","fieldtype":"Int","width":130},
     {"label":_("Actual Households"),"fieldname":"actual_households","fieldtype":"Int","width":125},
     {"label":_("HH Reach %"),"fieldname":"household_achievement","fieldtype":"Percent","width":95},
     {"label":_("Planned PWD"),"fieldname":"planned_pwd","fieldtype":"Int","width":105},
     {"label":_("Actual PWD"),"fieldname":"actual_pwd","fieldtype":"Int","width":100},
     {"label":_("Last Actual Update"),"fieldname":"last_actual_update","fieldtype":"Datetime","width":145},
     {"label":_("Finalized"),"fieldname":"actuals_finalized","fieldtype":"Check","width":80},
     {"label":_("Reach Status"),"fieldname":"reach_status","fieldtype":"Data","width":125},
     {"label":_("Data Quality"),"fieldname":"data_quality_status","fieldtype":"Data","width":110},
     {"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":260},
     {"label":_("Attention"),"fieldname":"beneficiary_attention","fieldtype":"Data","width":135}
    ]
    common_detail = [
     {"label":_("Project"),"fieldname":"project","fieldtype":"Link","options":"Project","width":150},
     {"label":_("Plan"),"fieldname":"plan","fieldtype":"Link","options":"Project Beneficiary Plan","width":165},
     {"label":_("Row Code"),"fieldname":"row_code","fieldtype":"Data","width":100},
     {"label":_("Reporting Period"),"fieldname":"reporting_period","fieldtype":"Data","width":130},
     {"label":_("From"),"fieldname":"period_from","fieldtype":"Date","width":95},
     {"label":_("To"),"fieldname":"period_to","fieldtype":"Date","width":95},
     {"label":_("Result"),"fieldname":"result_title","fieldtype":"Data","width":240},
     {"label":_("Activity"),"fieldname":"activity_title","fieldtype":"Data","width":250},
     {"label":_("Indicator"),"fieldname":"indicator_title","fieldtype":"Data","width":220},
     {"label":_("Sector"),"fieldname":"sector","fieldtype":"Data","width":145},
     {"label":_("Donors"),"fieldname":"donors","fieldtype":"Data","width":170},
     {"label":_("Partner"),"fieldname":"implementing_partner","fieldtype":"Link","options":"Supplier","width":150},
     {"label":_("Location"),"fieldname":"geographic_location","fieldtype":"Link","options":"Project Geographic Location","width":165},
     {"label":_("Governorate"),"fieldname":"governorate","fieldtype":"Data","width":115},
     {"label":_("District"),"fieldname":"district","fieldtype":"Data","width":115},
     {"label":_("Reach Type"),"fieldname":"reach_type","fieldtype":"Data","width":90},
     {"label":_("Counting Method"),"fieldname":"counting_method","fieldtype":"Data","width":145},
     {"label":_("Primary Unit"),"fieldname":"primary_unit","fieldtype":"Data","width":115},
     {"label":_("Planned Individuals"),"fieldname":"planned_individuals","fieldtype":"Int","width":120},
     {"label":_("Actual Individuals"),"fieldname":"actual_individuals","fieldtype":"Int","width":115},
     {"label":_("Reach %"),"fieldname":"individual_achievement","fieldtype":"Percent","width":90},
     {"label":_("Planned HH"),"fieldname":"planned_households","fieldtype":"Int","width":95},
     {"label":_("Actual HH"),"fieldname":"actual_households","fieldtype":"Int","width":90},
     {"label":_("HH Reach %"),"fieldname":"household_achievement","fieldtype":"Percent","width":95},
     {"label":_("Data Quality"),"fieldname":"data_quality","fieldtype":"Data","width":145},
     {"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":250}
    ]
    columns = base_exec
    rows = executive_data
    if view in ["Demographic","Geographic","Sector","Partner","Period Performance","Full"]:
        rows = detail_data
        columns = common_detail
    if view == "Demographic":
        columns = common_detail[:16] + [
         {"label":_("Planned Women 18+"),"fieldname":"planned_women","fieldtype":"Int","width":120},
         {"label":_("Actual Women 18+"),"fieldname":"actual_women","fieldtype":"Int","width":115},
         {"label":_("Planned Men 18+"),"fieldname":"planned_men","fieldtype":"Int","width":110},
         {"label":_("Actual Men 18+"),"fieldname":"actual_men","fieldtype":"Int","width":105},
         {"label":_("Planned Girls <18"),"fieldname":"planned_girls","fieldtype":"Int","width":115},
         {"label":_("Actual Girls <18"),"fieldname":"actual_girls","fieldtype":"Int","width":110},
         {"label":_("Planned Boys <18"),"fieldname":"planned_boys","fieldtype":"Int","width":115},
         {"label":_("Actual Boys <18"),"fieldname":"actual_boys","fieldtype":"Int","width":110},
         {"label":_("Planned PWD"),"fieldname":"planned_pwd","fieldtype":"Int","width":100},
         {"label":_("Actual PWD"),"fieldname":"actual_pwd","fieldtype":"Int","width":95},
         {"label":_("Planned Female-Headed HH"),"fieldname":"planned_female_headed_hh","fieldtype":"Int","width":150},
         {"label":_("Actual Female-Headed HH"),"fieldname":"actual_female_headed_hh","fieldtype":"Int","width":145},
         {"label":_("Planned Older Persons"),"fieldname":"planned_older_persons","fieldtype":"Int","width":140},
         {"label":_("Actual Older Persons"),"fieldname":"actual_older_persons","fieldtype":"Int","width":135},
         {"label":_("Displacement Status"),"fieldname":"displacement_status","fieldtype":"Data","width":135},
         {"label":_("Population Group"),"fieldname":"population_group","fieldtype":"Data","width":140},
         {"label":_("Beneficiary Category"),"fieldname":"beneficiary_category","fieldtype":"Data","width":150},
         {"label":_("Data Quality"),"fieldname":"data_quality","fieldtype":"Data","width":140},
         {"label":_("Quality Flags"),"fieldname":"quality_flags","fieldtype":"Data","width":240}
        ]
    if view == "Full":
        columns = common_detail + [
         {"label":_("Planned Women"),"fieldname":"planned_women","fieldtype":"Int","width":100},
         {"label":_("Planned Men"),"fieldname":"planned_men","fieldtype":"Int","width":95},
         {"label":_("Planned Girls"),"fieldname":"planned_girls","fieldtype":"Int","width":95},
         {"label":_("Planned Boys"),"fieldname":"planned_boys","fieldtype":"Int","width":95},
         {"label":_("Actual Women"),"fieldname":"actual_women","fieldtype":"Int","width":100},
         {"label":_("Actual Men"),"fieldname":"actual_men","fieldtype":"Int","width":95},
         {"label":_("Actual Girls"),"fieldname":"actual_girls","fieldtype":"Int","width":95},
         {"label":_("Actual Boys"),"fieldname":"actual_boys","fieldtype":"Int","width":95},
         {"label":_("Planned Other Units"),"fieldname":"planned_other_units","fieldtype":"Int","width":125},
         {"label":_("Actual Other Units"),"fieldname":"actual_other_units","fieldtype":"Int","width":120},
         {"label":_("Planned PWD"),"fieldname":"planned_pwd","fieldtype":"Int","width":95},
         {"label":_("Actual PWD"),"fieldname":"actual_pwd","fieldtype":"Int","width":90},
         {"label":_("Tracking Method"),"fieldname":"tracking_method","fieldtype":"Data","width":120},
         {"label":_("Data Source"),"fieldname":"data_source","fieldtype":"Data","width":170},
         {"label":_("Variance Explanation"),"fieldname":"variance_explanation","fieldtype":"Data","width":240},
         {"label":_("Notes"),"fieldname":"notes","fieldtype":"Data","width":220}
        ]

    # Summary uses authoritative plan totals and never mixes people with households.
    total_pi=0; total_ai=0; total_ph=0; total_ah=0; total_pwd=0; below=0; issues=0; finalized=0
    for r in executive_data:
        total_pi += int(r.get("planned_individuals") or 0); total_ai += int(r.get("actual_individuals") or 0)
        total_ph += int(r.get("planned_households") or 0); total_ah += int(r.get("actual_households") or 0)
        total_pwd += int(r.get("actual_pwd") or 0)
        if r.get("reach_status")=="Below Target": below += 1
        if r.get("data_quality_status")=="Issue": issues += 1
        if int(r.get("actuals_finalized") or 0)==1: finalized += 1
    report_summary = [
     {"value":len(executive_data),"label":_("Projects with Plans"),"indicator":"Blue"},
     {"value":total_pi,"label":_("Planned Individuals"),"indicator":"Blue"},
     {"value":total_ai,"label":_("Actual Individuals"),"indicator":"Green"},
     {"value":(float(total_ai)*100.0/float(total_pi)) if total_pi>0 else 0,"label":_("Overall Individual Reach %"),"datatype":"Percent","indicator":"Green"},
     {"value":total_ph,"label":_("Planned Households"),"indicator":"Blue"},
     {"value":total_ah,"label":_("Actual Households"),"indicator":"Green"},
     {"value":total_pwd,"label":_("Actual PWD"),"indicator":"Purple"},
     {"value":finalized,"label":_("Finalized Plans"),"indicator":"Green"},
     {"value":below,"label":_("Projects Below Target"),"indicator":"Orange"},
     {"value":issues,"label":_("Data Quality Issues"),"indicator":"Red"}
    ]
    chart = {"data":{"labels":[_("Below Target"),_("On Track"),_("Target Achieved"),_("Exceeded Target"),_("Not Reported")],"datasets":[{"name":_("Projects"),"values":[0,0,0,0,0]}]},"type":"donut"}
    for r in executive_data:
        s=r.get("reach_status")
        if s=="Below Target": chart["data"]["datasets"][0]["values"][0]=chart["data"]["datasets"][0]["values"][0]+1
        elif s=="On Track": chart["data"]["datasets"][0]["values"][1]=chart["data"]["datasets"][0]["values"][1]+1
        elif s=="Target Achieved": chart["data"]["datasets"][0]["values"][2]=chart["data"]["datasets"][0]["values"][2]+1
        elif s=="Exceeded Target": chart["data"]["datasets"][0]["values"][3]=chart["data"]["datasets"][0]["values"][3]+1
        elif s=="Not Reported": chart["data"]["datasets"][0]["values"][4]=chart["data"]["datasets"][0]["values"][4]+1
    message = _("Executive totals use submitted Project Beneficiary Plan summaries; when a detail dimension or date filter is active, totals are recalculated from matching Breakdown rows. Detail views use Beneficiary Breakdown rows. Activity Reach, Service Contacts, and Indirect Reach are not treated as unique people; review Quality Flags before aggregation.")
    data = (columns, rows, message, chart, report_summary, 1)
    return finalize_report_result(data or ([], []))


def _current_plans(plans):
    """Choose the latest active plan; use a cancelled plan only as history."""
    selected = {}
    active_counts = {}
    for plan in plans:
        if plan.docstatus != 2:
            active_counts[plan.project] = active_counts.get(plan.project, 0) + 1
        current = selected.get(plan.project)
        if not current or (current.docstatus == 2 and plan.docstatus != 2):
            selected[plan.project] = plan
    return selected, active_counts
