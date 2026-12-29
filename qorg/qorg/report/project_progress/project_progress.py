"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Project Progress and Performance v1.3 Exact Narrative Mapping

    filters = filters or {}
    view_mode = filters.get("view_mode") or "Executive"
    project_meta = frappe.get_meta("Project")

    common_columns = [
        {"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 135},
        {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 230},
        {"label": _("Stage"), "fieldname": "project_stage", "fieldtype": "Data", "width": 145},
        {"label": _("Health"), "fieldname": "project_health", "fieldtype": "Data", "width": 105}
    ]
    performance_columns = [
        {"label": _("Start Date"), "fieldname": "start_date", "fieldtype": "Date", "width": 100},
        {"label": _("End Date"), "fieldname": "end_date", "fieldtype": "Date", "width": 100},
        {"label": _("Time Elapsed"), "fieldname": "time_elapsed", "fieldtype": "Percent", "width": 105},
        {"label": _("Activity Progress"), "fieldname": "activity_progress", "fieldtype": "Percent", "width": 115},
        {"label": _("Indicator Achievement"), "fieldname": "indicator_achievement", "fieldtype": "Percent", "width": 130},
        {"label": _("Overall Progress"), "fieldname": "overall_progress", "fieldtype": "Percent", "width": 115},
        {"label": _("Schedule Variance"), "fieldname": "schedule_variance", "fieldtype": "Percent", "width": 115},
        {"label": _("Performance Level"), "fieldname": "performance_level", "fieldtype": "Data", "width": 125}
    ]
    management_columns = [
        {"label": _("Project Manager"), "fieldname": "project_manager_name", "fieldtype": "Data", "width": 155},
        {"label": _("Donor(s)"), "fieldname": "donor_display", "fieldtype": "Data", "width": 175},
        {"label": _("Sector(s)"), "fieldname": "sector_display", "fieldtype": "Data", "width": 160},
        {"label": _("Implementation Location(s)"), "fieldname": "location_display", "fieldtype": "Data", "width": 220},
        {"label": _("Implementing Partner(s)"), "fieldname": "partner_display", "fieldtype": "Data", "width": 195}
    ]
    activity_columns = [
        {"label": _("Activities"), "fieldname": "activity_total", "fieldtype": "Int", "width": 80},
        {"label": _("Completed"), "fieldname": "activity_completed", "fieldtype": "Int", "width": 85},
        {"label": _("In Progress"), "fieldname": "activity_in_progress", "fieldtype": "Int", "width": 90},
        {"label": _("Delayed"), "fieldname": "activity_delayed", "fieldtype": "Int", "width": 80},
        {"label": _("Not Started"), "fieldname": "activity_not_started", "fieldtype": "Int", "width": 95}
    ]
    indicator_columns = [
        {"label": _("Indicators"), "fieldname": "indicator_total", "fieldtype": "Int", "width": 85},
        {"label": _("On / Above Target"), "fieldname": "indicators_on_target", "fieldtype": "Int", "width": 115},
        {"label": _("Below Target"), "fieldname": "indicators_below_target", "fieldtype": "Int", "width": 100},
        {"label": _("Not Updated"), "fieldname": "indicators_not_updated", "fieldtype": "Int", "width": 100}
    ]
    update_columns = [
        {"label": _("Last Progress Update"), "fieldname": "last_update", "fieldtype": "Date", "width": 125},
        {"label": _("Update Status"), "fieldname": "update_status", "fieldtype": "Data", "width": 115},
        {"label": _("Update Age"), "fieldname": "update_age_days", "fieldtype": "Int", "width": 90},
        {"label": _("Management Attention"), "fieldname": "attention", "fieldtype": "Data", "width": 280}
     ]
    hq_columns = [
        {"label": _("Project Year"), "fieldname": "project_year", "fieldtype": "Int", "width": 85},
        {"label": _("Sectors"), "fieldname": "sector_display", "fieldtype": "Data", "width": 170},
        {"label": _("Donors"), "fieldname": "donor_display", "fieldtype": "Data", "width": 170},
        {"label": _("Implementation Locations"), "fieldname": "location_display", "fieldtype": "Data", "width": 220},
        {"label": _("Implementing Partners"), "fieldname": "partner_display", "fieldtype": "Data", "width": 190},
        {"label": _("Implementing Team"), "fieldname": "implementing_team", "fieldtype": "Data", "width": 220},
        {"label": _("Planned Individuals"), "fieldname": "planned_individuals", "fieldtype": "Int", "width": 120},
        {"label": _("Actual Individuals"), "fieldname": "actual_individuals", "fieldtype": "Int", "width": 115},
        {"label": _("Beneficiary UOM"), "fieldname": "beneficiary_uom", "fieldtype": "Data", "width": 115},
        {"label": _("Approval Date"), "fieldname": "approval_date", "fieldtype": "Date", "width": 105},
        {"label": _("Approved Budget"), "fieldname": "approved_budget", "fieldtype": "Currency", "options": "project_currency", "width": 130},
        {"label": _("Currency"), "fieldname": "project_currency", "fieldtype": "Link", "options": "Currency", "width": 85},
        {"label": _("Planned Start Date"), "fieldname": "start_date", "fieldtype": "Date", "width": 115},
        {"label": _("Planned End Date"), "fieldname": "end_date", "fieldtype": "Date", "width": 115},
        {"label": _("Actual Start Date"), "fieldname": "actual_start_date", "fieldtype": "Date", "width": 105},
        {"label": _("Latest Achievements"), "fieldname": "achievements_to_date", "fieldtype": "Data", "width": 260},
        {"label": _("Current Status Summary"), "fieldname": "current_status", "fieldtype": "Data", "width": 220},
        {"label": _("Reasons for Delay"), "fieldname": "reasons_for_delay", "fieldtype": "Data", "width": 240},
        {"label": _("Challenges and Deviations"), "fieldname": "challenges_and_deviations", "fieldtype": "Data", "width": 240},
        {"label": _("Corrective Actions"), "fieldname": "corrective_actions", "fieldtype": "Data", "width": 220}
    ]

    if view_mode == "Headquarters":
        columns = common_columns + hq_columns + performance_columns[2:8] + update_columns
    elif view_mode == "Activities":
        columns = common_columns + management_columns[0:1] + performance_columns[0:4] + activity_columns + update_columns
    elif view_mode == "Indicators":
        columns = common_columns + management_columns[0:1] + performance_columns[0:3] + performance_columns[4:8] + indicator_columns + update_columns
    elif view_mode == "Timeline":
        columns = common_columns + management_columns[0:1] + performance_columns + activity_columns[2:5] + update_columns
    elif view_mode == "Project Management":
        columns = common_columns + management_columns + performance_columns + activity_columns + indicator_columns + update_columns
    elif view_mode == "Full":
        columns = common_columns + hq_columns + management_columns[0:1] + performance_columns + activity_columns + indicator_columns + update_columns
    else:
        columns = common_columns + management_columns + performance_columns + [activity_columns[3], indicator_columns[2]] + update_columns

    project_fields = ["name", "project_name", "status", "is_active", "company", "expected_start_date", "expected_end_date", "percent_complete"]
    if project_meta.has_field("actual_start_date"):
        project_fields.append("actual_start_date")
    optional_fields = [
        "custom_project_stage", "custom_calculated_project_health", "custom_project_health",
        "custom_project_manager", "custom_activities_progress_percentage",
        "custom_indicators_achievement_percentage", "custom_time_elapsed_percentage",
        "custom_completed_activities", "custom_delayed_activities",
        "custom_latest_progress_update_date", "custom_progress_update_monitoring_status",
        "custom_project_currency", "custom_approved_funding_amount",
        "custom_current_implementation_budget", "custom_planned_individuals",
        "custom_actual_individuals", "custom_planned_households",
        "custom_actual_households", "custom_approval_date", "custom_actual_start_date",
        "custom_main_sector", "custom_beneficiary_uom", "custom_current_status",
        "custom_achievements_to_date", "custom_reasons_for_delay"
    ]
    for fieldname in optional_fields:
        if project_meta.has_field(fieldname):
            project_fields.append(fieldname)

    project_filters = {}
    project_values = filters.get("project") or []
    if project_values:
        project_filters["name"] = ["in", project_values]
    company_values = filters.get("company") or []
    if company_values:
        project_filters["company"] = ["in", company_values]
    stage_values = filters.get("project_stage") or []
    if stage_values and project_meta.has_field("custom_project_stage"):
        project_filters["custom_project_stage"] = ["in", stage_values]
    health_values = filters.get("project_health") or []
    if health_values and project_meta.has_field("custom_calculated_project_health"):
        project_filters["custom_calculated_project_health"] = ["in", health_values]
    manager_values = filters.get("project_manager") or []
    if manager_values and project_meta.has_field("custom_project_manager"):
        project_filters["custom_project_manager"] = ["in", manager_values]
    if int(filters.get("active_only") or 0) == 1:
        project_filters["is_active"] = "Yes"
    if int(filters.get("include_closed") or 0) != 1 and project_meta.has_field("custom_project_stage"):
        if stage_values:
            open_stage_values = []
            for stage_value in stage_values:
                if stage_value not in ["Closed", "Cancelled", "Rejected"]:
                    open_stage_values.append(stage_value)
            project_filters["custom_project_stage"] = ["in", open_stage_values] if open_stage_values else ["in", ["__none__"]]
        else:
            project_filters["custom_project_stage"] = ["not in", ["Closed", "Cancelled", "Rejected"]]

    projects = frappe.get_list("Project", filters=project_filters, fields=project_fields, order_by="expected_end_date asc, project_name asc", limit_page_length=0)
    current_date = frappe.utils.nowdate()
    rows = []

    activity_exists = frappe.db.exists("DocType", "Project Workplan Activity")
    indicator_exists = frappe.db.exists("DocType", "Project Indicator")
    activity_meta = frappe.get_meta("Project Workplan Activity") if activity_exists else None
    indicator_meta = frappe.get_meta("Project Indicator") if indicator_exists else None

    for project in projects:
        project_name = project.get("name")
        start_date = project.get("expected_start_date")
        end_date = project.get("expected_end_date")
        from_date = filters.get("from_date") or ""
        to_date = filters.get("to_date") or ""
        if from_date and end_date and str(end_date) < str(from_date):
            continue
        if to_date and start_date and str(start_date) > str(to_date):
            continue

        donor_display_mode = filters.get("donor_display_mode") or "Primary"
        sector_display_mode = filters.get("sector_display_mode") or "Primary"
        partner_display_mode = filters.get("partner_display_mode") or "All"
        location_display_mode = filters.get("location_display_mode") or "All"

        funding_rows = frappe.get_all("Project Funding Source", filters={"parent": project_name, "parenttype": "Project"}, fields=["donor", "is_primary_donor", "funding_status", "approval_date", "approved_amount_project_currency"], order_by="idx asc", limit_page_length=0)
        donor_names = []
        primary_donor = ""
        for funding_row in funding_rows:
            donor_name = funding_row.get("donor") or ""
            if donor_name and donor_name not in donor_names:
                donor_names.append(donor_name)
            if int(funding_row.get("is_primary_donor") or 0) == 1:
                primary_donor = donor_name
        if not primary_donor and donor_names:
            primary_donor = donor_names[0]
        funding_approval_date = None
        primary_funding_approval_date = None
        approved_funding_from_rows = 0.0
        for funding_row in funding_rows:
            funding_status = funding_row.get("funding_status") or ""
            if funding_status in ["Approved", "Partially Approved"]:
                approved_funding_from_rows += float(funding_row.get("approved_amount_project_currency") or 0)
                approval_value = funding_row.get("approval_date")
                if approval_value and (not funding_approval_date or str(approval_value) < str(funding_approval_date)):
                    funding_approval_date = approval_value
                if int(funding_row.get("is_primary_donor") or 0) == 1 and approval_value:
                    primary_funding_approval_date = approval_value
        if primary_funding_approval_date:
            funding_approval_date = primary_funding_approval_date
        selected_donors = filters.get("donor") or []
        if selected_donors:
            donor_match = False
            for selected_donor in selected_donors:
                if selected_donor in donor_names:
                    donor_match = True
            if not donor_match:
                continue

        sector_rows = frappe.get_all("Project Sector", filters={"parent": project_name, "parenttype": "Project"}, fields=["sector", "is_primary_sector"], order_by="idx asc", limit_page_length=0)
        sector_names = []
        primary_sector = ""
        for sector_row in sector_rows:
            sector_name = sector_row.get("sector") or ""
            if sector_name and sector_name not in sector_names:
                sector_names.append(sector_name)
            if int(sector_row.get("is_primary_sector") or 0) == 1:
                primary_sector = sector_name
        if not primary_sector and sector_names:
            primary_sector = sector_names[0]
        selected_sectors = filters.get("sector") or []
        if selected_sectors:
            sector_match = False
            for selected_sector in selected_sectors:
                if selected_sector in sector_names:
                    sector_match = True
            if not sector_match:
                continue

        partner_rows = frappe.get_all("Project Partner", filters={"parent": project_name, "parenttype": "Project"}, fields=["partner", "is_lead_partner"], order_by="idx asc", limit_page_length=0)
        partner_names = []
        lead_partner = ""
        for partner_row in partner_rows:
            partner_name = partner_row.get("partner") or ""
            if partner_name and partner_name not in partner_names:
                partner_names.append(partner_name)
            if int(partner_row.get("is_lead_partner") or 0) == 1:
                lead_partner = partner_name
        if not lead_partner and partner_names:
            lead_partner = partner_names[0]
        selected_partners = filters.get("implementing_partner") or []
        if selected_partners:
            partner_match = False
            for selected_partner in selected_partners:
                if selected_partner in partner_names:
                    partner_match = True
            if not partner_match:
                continue

        location_rows = frappe.get_all("Project Geographic Location", filters={"parent": project_name, "parenttype": "Project"}, fields=["governorate", "district", "is_primary_location"], order_by="idx asc", limit_page_length=0)
        governorate_names = []
        district_names = []
        location_pairs = []
        governorate = ""
        district = ""
        for location_row in location_rows:
            governorate_name = location_row.get("governorate") or ""
            district_name = location_row.get("district") or ""
            if governorate_name and governorate_name not in governorate_names:
                governorate_names.append(governorate_name)
            if district_name and district_name not in district_names:
                district_names.append(district_name)
            pair_value = governorate_name + "|||" + district_name
            if pair_value not in location_pairs:
                location_pairs.append(pair_value)
            if int(location_row.get("is_primary_location") or 0) == 1:
                governorate = governorate_name
                district = district_name
        if not governorate and location_rows:
            governorate = location_rows[0].get("governorate") or ""
            district = location_rows[0].get("district") or ""
        selected_governorates = filters.get("governorate") or []
        if selected_governorates:
            location_match = False
            for selected_governorate in selected_governorates:
                if selected_governorate in governorate_names:
                    location_match = True
            if not location_match:
                continue
        selected_districts = filters.get("district") or []
        if selected_districts:
            district_match = False
            for selected_district in selected_districts:
                if selected_district in district_names:
                    district_match = True
            if not district_match:
                continue

        project_manager = project.get("custom_project_manager") or ""
        project_manager_name = frappe.db.get_value("Employee", project_manager, "employee_name") if project_manager else ""

        donor_display = primary_donor if donor_display_mode == "Primary" else ", ".join(donor_names)
        sector_display = primary_sector if sector_display_mode == "Primary" else ", ".join(sector_names)
        partner_display = lead_partner if partner_display_mode == "Primary" else ", ".join(partner_names)
        primary_location = ""
        if governorate or district:
            primary_location = " - ".join([value for value in [governorate, district] if value])
        all_locations = []
        for location_row in location_rows:
            location_text = " - ".join([value for value in [location_row.get("governorate") or "", location_row.get("district") or ""] if value])
            if location_text and location_text not in all_locations:
                all_locations.append(location_text)
        location_display = primary_location if location_display_mode == "Primary" else ", ".join(all_locations)

        team_names = []
        if frappe.db.exists("DocType", "Project Core Team Assignment"):
            team_rows = frappe.get_all(
                "Project Core Team Assignment",
                filters={"parent": project_name, "parenttype": "Project", "active": 1},
                fields=["employee_name", "employee", "project_role"],
                order_by="idx asc",
                limit_page_length=0
            )
            for team_row in team_rows:
                team_name = team_row.get("employee_name") or team_row.get("employee") or ""
                team_role = team_row.get("project_role") or ""
                team_text = team_name + (" (" + team_role + ")" if team_role else "")
                if team_text and team_text not in team_names:
                    team_names.append(team_text)
        implementing_team = ", ".join(team_names)

        activity_total = 0
        activity_completed = int(project.get("custom_completed_activities") or 0)
        activity_delayed = int(project.get("custom_delayed_activities") or 0)
        activity_in_progress = 0
        activity_not_started = 0
        if activity_exists:
            activity_status_field = "status" if activity_meta.has_field("status") else ("activity_status" if activity_meta.has_field("activity_status") else "")
            activity_monitoring_field = "monitoring_status" if activity_meta.has_field("monitoring_status") else ""
            activity_fields = ["name"]
            if activity_status_field:
                activity_fields.append(activity_status_field)
            if activity_monitoring_field:
                activity_fields.append(activity_monitoring_field)
            activity_rows = frappe.get_list("Project Workplan Activity", filters={"project": project_name}, fields=activity_fields, limit_page_length=0)
            activity_total = len(activity_rows)
            if activity_status_field:
                completed_count = 0
                delayed_count = 0
                in_progress_count = 0
                not_started_count = 0
                for activity_row in activity_rows:
                    activity_status = activity_row.get(activity_status_field) or ""
                    activity_monitoring = activity_row.get(activity_monitoring_field) or "" if activity_monitoring_field else ""
                    if activity_status in ["Completed", "Complete"]:
                        completed_count += 1
                    elif activity_status in ["Delayed", "Overdue", "Behind Schedule"] or activity_monitoring in ["Overdue", "Critical", "Delayed"]:
                        delayed_count += 1
                    elif activity_status in ["In Progress", "Ongoing", "Started"]:
                        in_progress_count += 1
                    elif activity_status in ["Not Started", "Planned", "Open"]:
                        not_started_count += 1
                if completed_count:
                    activity_completed = completed_count
                if delayed_count:
                    activity_delayed = delayed_count
                activity_in_progress = in_progress_count
                activity_not_started = not_started_count

        indicator_total = 0
        indicators_on_target = 0
        indicators_below_target = 0
        indicators_not_updated = 0
        if indicator_exists:
            indicator_rows = frappe.get_list(
                "Project Indicator",
                filters={"project": project_name, "status": ["!=", "Inactive"]},
                fields=["name", "indicator_performance_status", "achievement_percentage", "last_reporting_date"],
                limit_page_length=0
            )
            indicator_total = len(indicator_rows)
            for indicator_row in indicator_rows:
                indicator_status = indicator_row.get("indicator_performance_status") or "Not Assessed"
                indicator_value = float(indicator_row.get("achievement_percentage") or 0)
                if indicator_status in ["Target Achieved", "Exceeded Target"] or indicator_value >= 100:
                    indicators_on_target += 1
                elif indicator_status in ["At Risk", "Critical"] or (indicator_row.get("last_reporting_date") and indicator_value < 100):
                    indicators_below_target += 1
                if not indicator_row.get("last_reporting_date"):
                    indicators_not_updated += 1

        time_elapsed = float(project.get("custom_time_elapsed_percentage") or 0)
        if time_elapsed == 0 and start_date and end_date:
            total_days = frappe.utils.date_diff(end_date, start_date)
            elapsed_days = frappe.utils.date_diff(current_date, start_date)
            if total_days > 0:
                time_elapsed = elapsed_days * 100 / total_days
                if time_elapsed < 0:
                    time_elapsed = 0
                if time_elapsed > 100:
                    time_elapsed = 100
        activity_progress = float(project.get("custom_activities_progress_percentage") or project.get("percent_complete") or 0)
        indicator_achievement = float(project.get("custom_indicators_achievement_percentage") or 0)
        overall_progress = 0.0
        if activity_total > 0 and indicator_total > 0:
            overall_progress = (activity_progress + indicator_achievement) / 2
        elif activity_total > 0:
            overall_progress = activity_progress
        elif indicator_total > 0:
            overall_progress = indicator_achievement
        schedule_variance = overall_progress - time_elapsed

        performance_level = "Not Assessed"
        if overall_progress > 0 or time_elapsed > 0:
            if schedule_variance >= 10:
                performance_level = "Ahead"
            elif schedule_variance >= -10:
                performance_level = "On Track"
            elif schedule_variance >= -25:
                performance_level = "Behind"
            else:
                performance_level = "Critical"

        last_update = project.get("custom_latest_progress_update_date")
        update_status = project.get("custom_progress_update_monitoring_status") or "Not Assessed"
        achievements_to_date = ""
        current_status = ""
        reasons_for_delay = ""
        challenges_and_deviations = ""
        corrective_actions = ""
        if frappe.db.exists("DocType", "Project Progress Update"):
            progress_meta = frappe.get_meta("Project Progress Update")
            progress_fields = ["name"]
            for progress_field in ["period_end_date", "cutoff_date", "reporting_period_label", "achievements", "current_status_summary", "reasons_for_delay", "executive_summary", "challenges", "corrective_actions", "next_steps", "remarks", "status", "approved_on"]:
                if progress_meta.has_field(progress_field):
                    progress_fields.append(progress_field)
            progress_updates = frappe.get_list("Project Progress Update", filters={"project": project_name, "status": "Approved"}, fields=progress_fields, order_by="period_end_date desc, approved_on desc, modified desc", limit=1)
            if progress_updates:
                latest_progress = progress_updates[0]
                if not last_update:
                    last_update = latest_progress.get("cutoff_date") or latest_progress.get("period_end_date") or latest_progress.get("approved_on")
                achievements_to_date = latest_progress.get("achievements") or ""
                current_status = latest_progress.get("current_status_summary") or ""
                reasons_for_delay = latest_progress.get("reasons_for_delay") or ""
                challenges_and_deviations = latest_progress.get("challenges") or ""
                corrective_actions = latest_progress.get("corrective_actions") or ""
        update_age_days = frappe.utils.date_diff(current_date, last_update) if last_update else 0
        project_health = project.get("custom_calculated_project_health") or project.get("custom_project_health") or "Not Assessed"

        attention_items = []
        if performance_level in ["Behind", "Critical"]:
            attention_items.append("Schedule performance " + performance_level)
        if activity_delayed:
            attention_items.append(str(activity_delayed) + " delayed activities")
        if indicators_below_target:
            attention_items.append(str(indicators_below_target) + " indicators below target")
        if update_status in ["Overdue", "Critical", "Update Required"]:
            attention_items.append("Progress update " + update_status)
        if project_health in ["At Risk", "Critical", "On Hold"]:
            attention_items.append("Project health " + project_health)

        selected_levels = filters.get("performance_level") or []
        if selected_levels and performance_level not in selected_levels:
            continue
        if int(filters.get("delayed_only") or 0) == 1 and activity_delayed == 0:
            continue
        if int(filters.get("update_required_only") or 0) == 1 and update_status not in ["Overdue", "Critical", "Update Required"]:
            continue
        if int(filters.get("attention_only") or 0) == 1 and not attention_items:
            continue

        row = {
            "project": project_name,
            "project_name": project.get("project_name"),
            "project_stage": project.get("custom_project_stage") or project.get("status"),
            "project_health": project_health,
            "project_manager": project_manager,
            "project_manager_name": project_manager_name,
            "primary_donor": primary_donor,
            "primary_sector": primary_sector,
            "governorate": governorate,
            "district": district,
            "implementing_partners": ", ".join(partner_names),
            "donor_display": donor_display,
            "sector_display": sector_display,
            "partner_display": partner_display,
            "location_display": location_display,
            "implementing_team": implementing_team,
            "project_year": int(str(start_date)[0:4]) if start_date else 0,
            "planned_individuals": int(project.get("custom_planned_individuals") or 0),
            "actual_individuals": int(project.get("custom_actual_individuals") or 0),
            "beneficiary_uom": project.get("custom_beneficiary_uom") or ("Individuals" if int(project.get("custom_planned_individuals") or 0) > 0 else ""),
            "approval_date": project.get("custom_approval_date") or funding_approval_date,
            "approved_budget": float(project.get("custom_approved_funding_amount") or approved_funding_from_rows or 0),
            "project_currency": project.get("custom_project_currency") or "",
            "actual_start_date": project.get("custom_actual_start_date") or project.get("actual_start_date"),
            "achievements_to_date": achievements_to_date,
            "current_status": current_status,
            "reasons_for_delay": reasons_for_delay,
            "challenges_and_deviations": challenges_and_deviations,
            "corrective_actions": corrective_actions,
            "start_date": start_date,
            "end_date": end_date,
            "time_elapsed": time_elapsed,
            "activity_progress": activity_progress,
            "indicator_achievement": indicator_achievement,
            "overall_progress": overall_progress,
            "schedule_variance": schedule_variance,
            "performance_level": performance_level,
            "activity_total": activity_total,
            "activity_completed": activity_completed,
            "activity_in_progress": activity_in_progress,
            "activity_delayed": activity_delayed,
            "activity_not_started": activity_not_started,
            "indicator_total": indicator_total,
            "indicators_on_target": indicators_on_target,
            "indicators_below_target": indicators_below_target,
            "indicators_not_updated": indicators_not_updated,
            "last_update": last_update,
            "update_status": update_status,
            "update_age_days": update_age_days,
            "attention": "; ".join(attention_items),
            "all_donors": "|||".join(donor_names),
            "all_sectors": "|||".join(sector_names),
            "all_partners": "|||".join(partner_names),
            "all_governorates": "|||".join(governorate_names),
            "all_districts": "|||".join(district_names),
            "location_pairs": ";;;".join(location_pairs)
        }
        attention_rank = 0
        if performance_level == "Critical": attention_rank += 100
        elif performance_level == "Behind": attention_rank += 70
        if project_health == "Critical": attention_rank += 60
        elif project_health == "At Risk": attention_rank += 40
        attention_rank += activity_delayed * 5
        if update_status == "Critical": attention_rank += 25
        elif update_status in ["Overdue", "Update Required"]: attention_rank += 15
        row["attention_rank"] = attention_rank
        rows.append(row)

    priority_rows = []
    normal_rows = []
    for report_row in rows:
        if int(report_row.get("attention_rank") or 0) > 0:
            priority_rows.append(report_row)
        else:
            normal_rows.append(report_row)
    ranked_priority_rows = []
    for rank_value in [200, 150, 120, 100, 80, 70, 50, 30, 10, 1]:
        for priority_row in priority_rows:
            if int(priority_row.get("attention_rank") or 0) >= rank_value and priority_row not in ranked_priority_rows:
                ranked_priority_rows.append(priority_row)
    rows = ranked_priority_rows + normal_rows

    total_projects = len(rows)
    on_track_projects = 0
    behind_projects = 0
    critical_projects = 0
    total_activity_progress = 0.0
    total_indicator_achievement = 0.0
    total_time_elapsed = 0.0
    progress_count = 0
    total_delayed = 0
    updates_required = 0
    for row in rows:
        if row.get("performance_level") in ["Ahead", "On Track"]: on_track_projects += 1
        if row.get("performance_level") == "Behind": behind_projects += 1
        if row.get("performance_level") == "Critical": critical_projects += 1
        total_activity_progress += float(row.get("activity_progress") or 0)
        total_indicator_achievement += float(row.get("indicator_achievement") or 0)
        total_time_elapsed += float(row.get("time_elapsed") or 0)
        total_delayed += int(row.get("activity_delayed") or 0)
        if row.get("update_status") in ["Overdue", "Critical", "Update Required"]: updates_required += 1
        progress_count += 1

    average_activity = total_activity_progress / progress_count if progress_count else 0
    average_indicator = total_indicator_achievement / progress_count if progress_count else 0
    average_time = total_time_elapsed / progress_count if progress_count else 0
    report_summary = [
        {"value": total_projects, "indicator": "Blue", "label": _("Projects"), "datatype": "Int"},
        {"value": on_track_projects, "indicator": "Green", "label": _("On Track / Ahead"), "datatype": "Int"},
        {"value": behind_projects, "indicator": "Orange", "label": _("Behind"), "datatype": "Int"},
        {"value": critical_projects, "indicator": "Red", "label": _("Critical"), "datatype": "Int"},
        {"value": total_delayed, "indicator": "Red" if total_delayed else "Green", "label": _("Delayed Activities"), "datatype": "Int"},
        {"value": updates_required, "indicator": "Orange" if updates_required else "Green", "label": _("Updates Required"), "datatype": "Int"}
    ]
    if average_activity > 0: report_summary.append({"value": round(average_activity,1), "indicator": "Blue", "label": _("Average Activity Progress"), "datatype": "Percent"})
    if average_indicator > 0: report_summary.append({"value": round(average_indicator,1), "indicator": "Blue", "label": _("Average Indicator Achievement"), "datatype": "Percent"})
    if average_time > 0: report_summary.append({"value": round(average_time,1), "indicator": "Blue", "label": _("Average Time Elapsed"), "datatype": "Percent"})

    chart_by = filters.get("chart_by") or "Performance Level"
    chart_field = "performance_level"
    if chart_by == "Health": chart_field = "project_health"
    elif chart_by == "Stage": chart_field = "project_stage"
    elif chart_by == "Manager": chart_field = "project_manager_name"
    elif chart_by == "Sector": chart_field = "primary_sector"
    elif chart_by == "Governorate": chart_field = "governorate"
    chart_counts = {}
    for row in rows:
        chart_key = row.get(chart_field) or _("Not Specified")
        chart_counts[chart_key] = chart_counts.get(chart_key, 0) + 1
    chart_labels = []
    chart_values = []
    for chart_key in chart_counts:
        chart_labels.append(chart_key)
        chart_values.append(chart_counts[chart_key])
    chart = {"data":{"labels":chart_labels,"datasets":[{"name":_("Projects"),"values":chart_values}]},"type":"donut" if chart_by in ["Performance Level","Health"] else "bar","height":320,"colors":["#2E7D32","#1565C0","#F9A825","#C62828","#6A1B9A","#00838F"]}
    message = _("No projects match the selected filters.") if not rows else _("Narrative fields are sourced from the latest Approved Project Progress Update. Actual Start Date is sourced from the Project record.")
    data = (columns, rows, message, chart, report_summary, 1)
    return finalize_report_result(data or ([], []))
