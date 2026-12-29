"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Project Portfolio Overview v1.9 Verified Integration

    filters = filters or {}
    view_mode = filters.get("view_mode") or "Executive"

    project_meta = frappe.get_meta("Project")

    common_columns = [
        {"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 135},
        {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 240},
        {"label": _("Stage"), "fieldname": "project_stage", "fieldtype": "Data", "width": 150},
        {"label": _("Health"), "fieldname": "project_health", "fieldtype": "Data", "width": 105}
    ]

    donor_columns = [
        {"label": _("Donor(s)"), "fieldname": "donor_display", "fieldtype": "Data", "width": 175},
        {"label": _("Funding Status"), "fieldname": "funding_status", "fieldtype": "Data", "width": 135},
        {"label": _("Sector(s)"), "fieldname": "sector_display", "fieldtype": "Data", "width": 155},
        {"label": _("Implementation Location(s)"), "fieldname": "location_display", "fieldtype": "Data", "width": 220},
        {"label": _("Start Date"), "fieldname": "start_date", "fieldtype": "Date", "width": 105},
        {"label": _("End Date"), "fieldname": "end_date", "fieldtype": "Date", "width": 105},
        {"label": _("Approved Funding"), "fieldname": "approved_funding", "fieldtype": "Currency", "options": "project_currency", "width": 145},
        {"label": _("Implementation Budget"), "fieldname": "implementation_budget", "fieldtype": "Currency", "options": "project_currency", "width": 155},
        {"label": _("Currency"), "fieldname": "project_currency", "fieldtype": "Link", "options": "Currency", "width": 85},
        {"label": _("Activities Progress"), "fieldname": "activities_progress", "fieldtype": "Percent", "width": 120},
        {"label": _("Indicator Achievement"), "fieldname": "indicator_achievement", "fieldtype": "Percent", "width": 130},
        {"label": _("Time Elapsed"), "fieldname": "time_elapsed", "fieldtype": "Percent", "width": 105},
        {"label": _("Planned Individuals"), "fieldname": "planned_individuals", "fieldtype": "Int", "width": 130},
        {"label": _("Actual Individuals"), "fieldname": "actual_individuals", "fieldtype": "Int", "width": 125},
        {"label": _("Planned Households"), "fieldname": "planned_households", "fieldtype": "Int", "width": 135},
        {"label": _("Actual Households"), "fieldname": "actual_households", "fieldtype": "Int", "width": 130}
    ]

    operations_columns = [
        {"label": _("Project Manager"), "fieldname": "project_manager", "fieldtype": "Link", "options": "Employee", "width": 145},
        {"label": _("Status"), "fieldname": "status", "fieldtype": "Data", "width": 95},
        {"label": _("Implementation Modality"), "fieldname": "implementation_modality", "fieldtype": "Data", "width": 155},
        {"label": _("Implementing Partners"), "fieldname": "implementing_partners", "fieldtype": "Data", "width": 190},
        {"label": _("Partners"), "fieldname": "partner_count", "fieldtype": "Int", "width": 80},
        {"label": _("Completed Activities"), "fieldname": "completed_activities", "fieldtype": "Int", "width": 135},
        {"label": _("Delayed Activities"), "fieldname": "delayed_activities", "fieldtype": "Int", "width": 125},
        {"label": _("Critical Risks"), "fieldname": "critical_risks", "fieldtype": "Int", "width": 105},
        {"label": _("Critical Issues"), "fieldname": "critical_issues", "fieldtype": "Int", "width": 105},
        {"label": _("Open Change Requests"), "fieldname": "open_changes", "fieldtype": "Int", "width": 135},
        {"label": _("Overdue Deliverables"), "fieldname": "overdue_deliverables", "fieldtype": "Int", "width": 135},
        {"label": _("Last Progress Update"), "fieldname": "last_update", "fieldtype": "Date", "width": 125},
        {"label": _("Update Status"), "fieldname": "update_status", "fieldtype": "Data", "width": 120},
        {"label": _("Management Attention"), "fieldname": "attention", "fieldtype": "Data", "width": 250}
    ]

    if view_mode == "Donor":
        columns = common_columns + donor_columns
    elif view_mode == "Operations":
        columns = common_columns + operations_columns
    elif view_mode == "Full":
        columns = common_columns + donor_columns + operations_columns
    else:
        columns = common_columns + [
            donor_columns[0], donor_columns[2], donor_columns[3], donor_columns[4],
            donor_columns[5], donor_columns[7], donor_columns[9], donor_columns[10],
            donor_columns[12], donor_columns[13]
        ] + [
            operations_columns[6], operations_columns[7], operations_columns[8],
            operations_columns[9], operations_columns[11], operations_columns[12],
            operations_columns[13]
        ]

    project_fields = [
        "name", "project_name", "status", "is_active", "company",
        "expected_start_date", "expected_end_date", "percent_complete"
    ]
    optional_project_fields = [
        "custom_project_stage", "custom_calculated_project_health", "custom_project_health",
        "custom_funding_status", "custom_implementation_modality", "custom_project_manager",
        "custom_project_currency", "custom_approved_funding_amount",
        "custom_current_implementation_budget", "custom_activities_progress_percentage",
        "custom_indicators_achievement_percentage", "custom_time_elapsed_percentage",
        "custom_completed_activities", "custom_delayed_activities",
        "custom_latest_progress_update_date", "custom_progress_update_monitoring_status",
        "custom_planned_individuals", "custom_actual_individuals",
        "custom_planned_households", "custom_actual_households",
        "custom_beneficiary_plan_status"
    ]
    for fieldname in optional_project_fields:
        if project_meta.has_field(fieldname):
            project_fields.append(fieldname)

    project_filters = {}
    project_values = filters.get("project") or []
    if project_values:
        project_filters["name"] = ["in", project_values]
    company_values = filters.get("company") or []
    if company_values:
        project_filters["company"] = ["in", company_values]
    implementation_modality_values = filters.get("implementation_modality") or []
    if implementation_modality_values and project_meta.has_field("custom_implementation_modality"):
        project_filters["custom_implementation_modality"] = ["in", implementation_modality_values]
    project_currency_values = filters.get("project_currency") or []
    if project_currency_values and project_meta.has_field("custom_project_currency"):
        project_filters["custom_project_currency"] = ["in", project_currency_values]
    project_stage_values = filters.get("project_stage") or []
    if project_stage_values and project_meta.has_field("custom_project_stage"):
        project_filters["custom_project_stage"] = ["in", project_stage_values]
    funding_status_values = filters.get("funding_status") or []
    if funding_status_values and project_meta.has_field("custom_funding_status"):
        project_filters["custom_funding_status"] = ["in", funding_status_values]
    project_health_values = filters.get("project_health") or []
    if project_health_values and project_meta.has_field("custom_calculated_project_health"):
        project_filters["custom_calculated_project_health"] = ["in", project_health_values]
    if int(filters.get("active_only") or 0) == 1:
        project_filters["is_active"] = "Yes"
    if int(filters.get("include_closed") or 0) != 1 and project_meta.has_field("custom_project_stage"):
        if project_stage_values:
            open_stage_values = []
            for stage_value in project_stage_values:
                if stage_value not in ["Closed", "Cancelled", "Rejected"]:
                    open_stage_values.append(stage_value)
            project_filters["custom_project_stage"] = ["in", open_stage_values] if open_stage_values else ["in", ["__none__"]]
        else:
            project_filters["custom_project_stage"] = ["not in", ["Closed", "Cancelled", "Rejected"]]
    project_manager_values = filters.get("project_manager") or []
    if project_manager_values and project_meta.has_field("custom_project_manager"):
        project_filters["custom_project_manager"] = ["in", project_manager_values]

    projects = frappe.get_list(
        "Project",
        filters=project_filters,
        fields=project_fields,
        order_by="expected_end_date asc, project_name asc",
        limit_page_length=0
    )

    rows = []
    for project in projects:
        start_date = str(project.get("expected_start_date") or "")
        end_date = str(project.get("expected_end_date") or "")
        from_date = str(filters.get("from_date") or "")
        to_date = str(filters.get("to_date") or "")
        if from_date and end_date and end_date < from_date:
            continue
        if to_date and start_date and start_date > to_date:
            continue

        project_name = project.get("name")
        donor_display_mode = filters.get("donor_display_mode") or "Primary"
        sector_display_mode = filters.get("sector_display_mode") or "Primary"
        partner_display_mode = filters.get("partner_display_mode") or "All"
        location_display_mode = filters.get("location_display_mode") or "Primary"

        primary_donor = ""
        funding_rows = frappe.get_all(
            "Project Funding Source",
            filters={"parent": project_name, "parenttype": "Project"},
            fields=["donor", "is_primary_donor", "funding_status", "approved_amount_project_currency"],
            order_by="idx asc",
            limit_page_length=0
        )
        for funding_row in funding_rows:
            if int(funding_row.get("is_primary_donor") or 0) == 1:
                primary_donor = funding_row.get("donor") or ""
                break
        if not primary_donor and funding_rows:
            primary_donor = funding_rows[0].get("donor") or ""
        donor_names = []
        for funding_row in funding_rows:
            donor_name = funding_row.get("donor") or ""
            if donor_name and donor_name not in donor_names:
                donor_names.append(donor_name)
        donor_values = filters.get("donor") or []
        if donor_values:
            donor_match = False
            for donor_value in donor_values:
                if donor_value in donor_names:
                    donor_match = True
            if not donor_match:
                continue

        primary_sector = ""
        sector_rows = frappe.get_all(
            "Project Sector",
            filters={"parent": project_name, "parenttype": "Project"},
            fields=["sector", "is_primary_sector"],
            order_by="idx asc",
            limit_page_length=0
        )
        for sector_row in sector_rows:
            if int(sector_row.get("is_primary_sector") or 0) == 1:
                primary_sector = sector_row.get("sector") or ""
                break
        if not primary_sector and sector_rows:
            primary_sector = sector_rows[0].get("sector") or ""
        sector_names = []
        for sector_row in sector_rows:
            sector_name = sector_row.get("sector") or ""
            if sector_name and sector_name not in sector_names:
                sector_names.append(sector_name)
        sector_values = filters.get("sector") or []
        if sector_values:
            sector_match = False
            for sector_value in sector_values:
                if sector_value in sector_names:
                    sector_match = True
            if not sector_match:
                continue

        governorate = ""
        district = ""
        location_rows = frappe.get_all(
            "Project Geographic Location",
            filters={"parent": project_name, "parenttype": "Project"},
            fields=["governorate", "district", "is_primary_location"],
            order_by="idx asc",
            limit_page_length=0
        )
        selected_location = None
        for location_row in location_rows:
            if int(location_row.get("is_primary_location") or 0) == 1:
                selected_location = location_row
                break
        if not selected_location and location_rows:
            selected_location = location_rows[0]
        if selected_location:
            governorate = selected_location.get("governorate") or ""
            district = selected_location.get("district") or ""
        governorate_names = []
        district_names = []
        for location_row in location_rows:
            governorate_name = location_row.get("governorate") or ""
            district_name = location_row.get("district") or ""
            if governorate_name and governorate_name not in governorate_names:
                governorate_names.append(governorate_name)
            if district_name and district_name not in district_names:
                district_names.append(district_name)
        governorate_values = filters.get("governorate") or []
        if governorate_values:
            governorate_match = False
            for governorate_value in governorate_values:
                if governorate_value in governorate_names:
                    governorate_match = True
            if not governorate_match:
                continue
        district_values = filters.get("district") or []
        if district_values:
            district_match = False
            for district_value in district_values:
                if district_value in district_names:
                    district_match = True
            if not district_match:
                continue

        donor_display = primary_donor if donor_display_mode == "Primary" else ", ".join(donor_names)
        sector_display = primary_sector if sector_display_mode == "Primary" else ", ".join(sector_names)
        location_display_values = []
        for location_row in location_rows:
            location_text = " - ".join([value for value in [location_row.get("governorate") or "", location_row.get("district") or ""] if value])
            if location_text and location_text not in location_display_values:
                location_display_values.append(location_text)
        primary_location_display = " - ".join([value for value in [governorate, district] if value])
        location_display = primary_location_display if location_display_mode == "Primary" else ", ".join(location_display_values)

        derived_funding_status = project.get("custom_funding_status") or ""
        if not derived_funding_status:
            funding_status_list = []
            for funding_row in funding_rows:
                funding_row_status = funding_row.get("funding_status") or ""
                if funding_row_status and funding_row_status not in funding_status_list:
                    funding_status_list.append(funding_row_status)
            if "Approved" in funding_status_list:
                derived_funding_status = "Approved"
            elif "Partially Approved" in funding_status_list:
                derived_funding_status = "Partially Approved"
            elif funding_status_list:
                derived_funding_status = funding_status_list[0]

        critical_risks = len(frappe.get_list(
            "Project Risk",
            filters={
                "project": project_name,
                "status": ["not in", ["Closed", "Inactive"]],
                "residual_risk_level": "Critical"
            },
            fields=["name"],
            limit_page_length=0
        ))

        critical_issues = len(frappe.get_list(
            "Issue",
            filters={
                "project": project_name,
                "status": ["not in", ["Resolved", "Closed", "Cancelled"]],
                "custom_project_issue_severity": "Critical"
            },
            fields=["name"],
            limit_page_length=0
        ))

        open_changes = len(frappe.get_list(
            "Project Change Request",
            filters={
                "project": project_name,
                "docstatus": 1,
                "implementation_status": ["in", ["Not Started", "In Progress", "Implementation Failed"]]
            },
            fields=["name"],
            limit_page_length=0
        ))

        overdue_deliverables = 0
        if frappe.db.exists("DocType", "Project Compliance Deliverable"):
            compliance_meta = frappe.get_meta("Project Compliance Deliverable")
            due_field = "submission_due_date" if compliance_meta.has_field("submission_due_date") else ""
            state_field = "status"
            if due_field and compliance_meta.has_field(state_field):
                overdue_deliverables = len(frappe.get_list(
                    "Project Compliance Deliverable",
                    filters={
                        "project": project_name,
                        due_field: ["<", frappe.utils.nowdate()],
                        state_field: ["not in", ["Approved", "Waived", "Rejected", "Cancelled"]]
                    },
                    fields=["name"],
                    limit_page_length=0
                ))

        partner_rows = frappe.get_all(
            "Project Partner",
            filters={"parent": project_name, "parenttype": "Project"},
            fields=["partner", "is_lead_partner"],
            order_by="idx asc",
            limit_page_length=0
        )
        partner_count = len(partner_rows)
        partner_names = []
        for partner_row in partner_rows:
            partner_name = partner_row.get("partner") or ""
            if partner_name and partner_name not in partner_names:
                partner_names.append(partner_name)
        implementing_partners = ", ".join(partner_names)
        lead_partner = ""
        for partner_row in partner_rows:
            if int(partner_row.get("is_lead_partner") or 0) == 1:
                lead_partner = partner_row.get("partner") or ""
                break
        if not lead_partner and partner_names:
            lead_partner = partner_names[0]
        partner_display = lead_partner if partner_display_mode == "Primary" else implementing_partners
        implementing_partner_values = filters.get("implementing_partner") or []
        if implementing_partner_values:
            partner_match = False
            for implementing_partner_value in implementing_partner_values:
                if implementing_partner_value in partner_names:
                    partner_match = True
            if not partner_match:
                continue

        latest_progress_update = None
        if frappe.db.exists("DocType", "Project Progress Update"):
            approved_updates = frappe.get_list(
                "Project Progress Update",
                filters={"project": project_name, "status": "Approved"},
                fields=["name", "cutoff_date", "period_end_date", "approved_on"],
                order_by="period_end_date desc, approved_on desc, modified desc",
                limit=1
            )
            if approved_updates:
                latest_progress_update = approved_updates[0]

        project_health = (
            project.get("custom_calculated_project_health")
            or project.get("custom_project_health")
            or "Not Assessed"
        )
        completed_activities = int(project.get("custom_completed_activities") or 0)
        delayed_activities = int(project.get("custom_delayed_activities") or 0)
        if frappe.db.exists("DocType", "Project Workplan Activity"):
            activity_meta = frappe.get_meta("Project Workplan Activity")
            activity_status_field = "status" if activity_meta.has_field("status") else ("activity_status" if activity_meta.has_field("activity_status") else "")
            activity_monitoring_field = "monitoring_status" if activity_meta.has_field("monitoring_status") else ""
            activity_fields = ["name"]
            if activity_status_field:
                activity_fields.append(activity_status_field)
            if activity_monitoring_field:
                activity_fields.append(activity_monitoring_field)
            activity_rows = frappe.get_list("Project Workplan Activity", filters={"project": project_name}, fields=activity_fields, limit_page_length=0)
            if activity_rows:
                completed_count = 0
                delayed_count = 0
                for activity_row in activity_rows:
                    activity_status = activity_row.get(activity_status_field) or "" if activity_status_field else ""
                    activity_monitoring = activity_row.get(activity_monitoring_field) or "" if activity_monitoring_field else ""
                    if activity_status in ["Completed", "Complete"]:
                        completed_count += 1
                    if activity_status in ["Delayed", "Overdue", "Behind Schedule"] or activity_monitoring in ["Overdue", "Critical", "Delayed"]:
                        delayed_count += 1
                completed_activities = completed_count
                delayed_activities = delayed_count
        update_status = project.get("custom_progress_update_monitoring_status") or ""

        attention_items = []
        if project_health in ["At Risk", "Critical", "On Hold"]:
            attention_items.append(str(project_health))
        if delayed_activities:
            attention_items.append(str(delayed_activities) + " delayed activities")
        if critical_risks:
            attention_items.append(str(critical_risks) + " critical risks")
        if critical_issues:
            attention_items.append(str(critical_issues) + " critical issues")
        if open_changes:
            attention_items.append(str(open_changes) + " open change requests")
        if overdue_deliverables:
            attention_items.append(str(overdue_deliverables) + " overdue deliverables")
        if update_status in ["Overdue", "Critical", "Update Required"]:
            attention_items.append("progress update " + str(update_status))

        project_manager = project.get("custom_project_manager") or ""
        project_manager_name = ""
        if project_manager:
            project_manager_name = frappe.db.get_value("Employee", project_manager, "employee_name") or project_manager

        location_pairs = []
        for location_row in location_rows:
            pair_governorate = location_row.get("governorate") or ""
            pair_district = location_row.get("district") or ""
            pair_value = pair_governorate + "|||" + pair_district
            if pair_value not in location_pairs:
                location_pairs.append(pair_value)

        row = {
            "project": project_name,
            "project_name": project.get("project_name"),
            "project_stage": project.get("custom_project_stage") or project.get("status"),
            "project_health": project_health,
            "status": project.get("status"),
            "project_manager": project_manager,
            "project_manager_name": project_manager_name,
            "all_donors": "|||".join(donor_names),
            "all_sectors": "|||".join(sector_names),
            "all_partners": "|||".join(partner_names),
            "all_governorates": "|||".join(governorate_names),
            "all_districts": "|||".join(district_names),
            "location_pairs": ";;;".join(location_pairs),
            "primary_donor": primary_donor,
            "donor_display": donor_display,
            "funding_status": derived_funding_status,
            "primary_sector": primary_sector,
            "sector_display": sector_display,
            "governorate": governorate,
            "district": district,
            "location_display": location_display,
            "start_date": project.get("expected_start_date"),
            "end_date": project.get("expected_end_date"),
            "approved_funding": float(project.get("custom_approved_funding_amount") or 0),
            "implementation_budget": float(project.get("custom_current_implementation_budget") or 0),
            "project_currency": project.get("custom_project_currency"),
            "implementation_modality": project.get("custom_implementation_modality"),
            "activities_progress": float(project.get("custom_activities_progress_percentage") or project.get("percent_complete") or 0),
            "indicator_achievement": float(project.get("custom_indicators_achievement_percentage") or 0),
            "time_elapsed": float(project.get("custom_time_elapsed_percentage") or 0),
            "planned_individuals": int(project.get("custom_planned_individuals") or 0),
            "actual_individuals": int(project.get("custom_actual_individuals") or 0),
            "planned_households": int(project.get("custom_planned_households") or 0),
            "actual_households": int(project.get("custom_actual_households") or 0),
            "partner_count": partner_count,
            "implementing_partners": implementing_partners,
            "partner_display": partner_display,
            "completed_activities": completed_activities,
            "delayed_activities": delayed_activities,
            "critical_risks": critical_risks,
            "critical_issues": critical_issues,
            "open_changes": open_changes,
            "overdue_deliverables": overdue_deliverables,
            "last_update": (latest_progress_update.get("cutoff_date") or latest_progress_update.get("period_end_date") or latest_progress_update.get("approved_on")) if latest_progress_update else project.get("custom_latest_progress_update_date"),
            "update_status": update_status,
            "attention": "; ".join(attention_items)
        }

        attention_rank = 0
        if project_health == "Critical":
            attention_rank = 100
        elif project_health == "At Risk":
            attention_rank = 80
        elif project_health == "On Hold":
            attention_rank = 70
        attention_rank += critical_risks * 10
        attention_rank += critical_issues * 10
        attention_rank += overdue_deliverables * 5
        attention_rank += delayed_activities * 3
        attention_rank += open_changes * 2
        if update_status == "Critical":
            attention_rank += 20
        elif update_status in ["Overdue", "Update Required"]:
            attention_rank += 10
        row["attention_rank"] = attention_rank

        if int(filters.get("attention_only") or 0) == 1 and not row.get("attention"):
            continue
        rows.append(row)

    priority_rows = []
    normal_rows = []
    for portfolio_row in rows:
        if int(portfolio_row.get("attention_rank") or 0) > 0:
            priority_rows.append(portfolio_row)
        else:
            normal_rows.append(portfolio_row)
    ranked_priority_rows = []
    for rank_value in [200, 150, 120, 100, 80, 70, 50, 30, 10, 1]:
        for priority_row in priority_rows:
            row_rank = int(priority_row.get("attention_rank") or 0)
            if row_rank >= rank_value and priority_row not in ranked_priority_rows:
                ranked_priority_rows.append(priority_row)
    priority_rows = ranked_priority_rows
    rows = priority_rows + normal_rows

    total_projects = len(rows)
    active_projects = 0
    under_implementation = 0
    attention_projects = 0
    critical_projects = 0
    planned_individuals = 0
    actual_individuals = 0
    currencies = []
    implementation_budget = 0.0
    total_activity_progress = 0.0
    total_indicator_progress = 0.0
    activity_progress_count = 0
    indicator_progress_count = 0
    total_delayed_activities = 0
    total_critical_risks = 0
    total_critical_issues = 0

    for row in rows:
        if row.get("project_stage") not in ["Closed", "Cancelled", "Rejected"]:
            active_projects += 1
        if row.get("project_stage") == "Under Implementation":
            under_implementation += 1
        if row.get("attention"):
            attention_projects += 1
        if row.get("project_health") == "Critical":
            critical_projects += 1
        activity_value = float(row.get("activities_progress") or 0)
        indicator_value = float(row.get("indicator_achievement") or 0)
        total_activity_progress += activity_value
        activity_progress_count += 1
        total_indicator_progress += indicator_value
        indicator_progress_count += 1
        total_delayed_activities += int(row.get("delayed_activities") or 0)
        total_critical_risks += int(row.get("critical_risks") or 0)
        total_critical_issues += int(row.get("critical_issues") or 0)
        planned_individuals += int(row.get("planned_individuals") or 0)
        actual_individuals += int(row.get("actual_individuals") or 0)
        implementation_budget += float(row.get("implementation_budget") or 0)
        currency = row.get("project_currency") or ""
        if currency and currency not in currencies:
            currencies.append(currency)

    average_activity_progress = (
        total_activity_progress / activity_progress_count if activity_progress_count else 0
    )
    average_indicator_progress = (
        total_indicator_progress / indicator_progress_count if indicator_progress_count else 0
    )

    report_summary = [
        {"value": total_projects, "indicator": "Blue", "label": _("Projects"), "datatype": "Int"},
        {"value": active_projects, "indicator": "Green", "label": _("Active"), "datatype": "Int"},
        {"value": under_implementation, "indicator": "Blue", "label": _("Under Implementation"), "datatype": "Int"},
        {"value": attention_projects, "indicator": "Red" if attention_projects else "Green", "label": _("Need Attention"), "datatype": "Int"},
        {"value": critical_projects, "indicator": "Red" if critical_projects else "Green", "label": _("Critical Projects"), "datatype": "Int"},
        {"value": total_delayed_activities, "indicator": "Orange" if total_delayed_activities else "Green", "label": _("Delayed Activities"), "datatype": "Int"}
    ]

    if average_activity_progress > 0:
        report_summary.append({"value": round(average_activity_progress, 1), "indicator": "Blue", "label": _("Average Activity Progress"), "datatype": "Percent"})
    if average_indicator_progress > 0:
        report_summary.append({"value": round(average_indicator_progress, 1), "indicator": "Blue", "label": _("Average Indicator Achievement"), "datatype": "Percent"})
    if planned_individuals > 0 or actual_individuals > 0:
        report_summary.append({"value": planned_individuals, "indicator": "Blue", "label": _("Planned Individuals"), "datatype": "Int"})
        report_summary.append({"value": actual_individuals, "indicator": "Green", "label": _("Actual Individuals"), "datatype": "Int"})
    if len(currencies) == 1 and implementation_budget > 0:
        report_summary.append({
            "value": implementation_budget,
            "indicator": "Blue",
            "label": _("Implementation Budget") + " (" + currencies[0] + ")",
            "datatype": "Currency",
            "currency": currencies[0]
        })

    chart_by = filters.get("chart_by") or "Stage"
    chart_field = "project_stage"
    if chart_by == "Health":
        chart_field = "project_health"
    elif chart_by == "Sector":
        chart_field = "primary_sector"
    elif chart_by == "Governorate":
        chart_field = "governorate"
    elif chart_by == "Donor":
        chart_field = "primary_donor"

    chart_counts = {}
    for row in rows:
        chart_key = row.get(chart_field) or _("Not Specified")
        chart_counts[chart_key] = chart_counts.get(chart_key, 0) + 1

    chart_labels = []
    chart_values = []
    for chart_key in chart_counts:
        chart_labels.append(chart_key)
        chart_values.append(chart_counts[chart_key])

    chart = {
        "data": {
            "labels": chart_labels,
            "datasets": [{"name": _("Projects"), "values": chart_values}]
        },
        "type": "donut" if chart_by == "Health" else "bar",
        "height": 320,
        "colors": ["#1565C0", "#2E7D32", "#F9A825", "#C62828", "#6A1B9A", "#00838F"]
    }

    message = ""
    if not rows:
        message = _("No projects match the selected filters.")
    elif len(currencies) > 1:
        message = _("The portfolio contains multiple currencies. Monetary totals are intentionally excluded from the summary cards.")

    data = (columns, rows, message, chart, report_summary, 1)
    return finalize_report_result(data or ([], []))
