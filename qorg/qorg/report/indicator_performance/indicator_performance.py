"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result


def execute(filters=None):
    # Indicator Performance Tracking Table v2.1 - Exact Project Cycle Mapping

    filters = filters or {}
    view_mode = filters.get("view_mode") or "Standard IPTT"
    layout_mode = filters.get("layout_mode") or "Period Rows"
    period_grouping = filters.get("period_grouping") or "Plan Period"
    matrix_measure = filters.get("matrix_measure") or "Target and Actual"

    base_columns = [
        {"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 125},
        {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 210},
        {"label": _("Stage"), "fieldname": "project_stage", "fieldtype": "Data", "width": 125},
        {"label": _("Result"), "fieldname": "result_title", "fieldtype": "Data", "width": 190},
        {"label": _("Indicator Code"), "fieldname": "indicator_code", "fieldtype": "Data", "width": 100},
        {"label": _("Indicator"), "fieldname": "indicator_name", "fieldtype": "Link", "options": "Project Indicator", "width": 250},
        {"label": _("Indicator Level"), "fieldname": "indicator_level", "fieldtype": "Data", "width": 105},
        {"label": _("Indicator Source"), "fieldname": "indicator_source", "fieldtype": "Data", "width": 130},
        {"label": _("Unit"), "fieldname": "unit_of_measure", "fieldtype": "Data", "width": 85},
        {"label": _("Aggregation"), "fieldname": "aggregation_method", "fieldtype": "Data", "width": 145},
        {"label": _("Direction"), "fieldname": "improvement_direction", "fieldtype": "Data", "width": 110},
        {"label": _("Baseline"), "fieldname": "baseline", "fieldtype": "Float", "width": 80},
        {"label": _("LOA Target"), "fieldname": "overall_target", "fieldtype": "Float", "width": 90},
        {"label": _("Period"), "fieldname": "period_label", "fieldtype": "Data", "width": 115},
        {"label": _("Period Start"), "fieldname": "period_start", "fieldtype": "Date", "width": 95},
        {"label": _("Period End"), "fieldname": "period_end", "fieldtype": "Date", "width": 95},
        {"label": _("Period Target"), "fieldname": "period_target", "fieldtype": "Float", "width": 95},
        {"label": _("Period Actual"), "fieldname": "period_actual", "fieldtype": "Float", "width": 95},
        {"label": _("Cumulative Target"), "fieldname": "cumulative_target", "fieldtype": "Float", "width": 115},
        {"label": _("Cumulative Actual"), "fieldname": "cumulative_actual", "fieldtype": "Float", "width": 115},
        {"label": _("Achievement"), "fieldname": "achievement_percentage", "fieldtype": "Percent", "width": 95},
        {"label": _("Variance"), "fieldname": "variance", "fieldtype": "Float", "width": 85},
        {"label": _("Performance"), "fieldname": "performance_status", "fieldtype": "Data", "width": 120},
        {"label": _("Data Quality"), "fieldname": "data_quality", "fieldtype": "Data", "width": 120},
        {"label": _("Reporting Update"), "fieldname": "progress_update", "fieldtype": "Link", "options": "Project Progress Update", "width": 145},
        {"label": _("Reporting Date"), "fieldname": "last_result_date", "fieldtype": "Date", "width": 100},
        {"label": _("Frequency"), "fieldname": "frequency", "fieldtype": "Data", "width": 95},
        {"label": _("Collection Responsible"), "fieldname": "collection_responsible_name", "fieldtype": "Data", "width": 150},
        {"label": _("Verification Responsible"), "fieldname": "verification_responsible_name", "fieldtype": "Data", "width": 150},
        {"label": _("Approval Responsible"), "fieldname": "approval_responsible_name", "fieldtype": "Data", "width": 145},
        {"label": _("Data Source"), "fieldname": "data_source", "fieldtype": "Data", "width": 165},
        {"label": _("Means of Verification"), "fieldname": "means_of_verification", "fieldtype": "Data", "width": 175},
        {"label": _("Result Narrative"), "fieldname": "comments", "fieldtype": "Data", "width": 220},
        {"label": _("Variance Reason"), "fieldname": "variance_reason", "fieldtype": "Data", "width": 190},
        {"label": _("Corrective Action"), "fieldname": "corrective_action", "fieldtype": "Data", "width": 190}
    ]

    if view_mode == "Donor IPTT":
        column_names = ["project", "project_name", "result_title", "indicator_code", "indicator_name", "indicator_level", "unit_of_measure", "baseline", "overall_target", "period_label", "period_target", "period_actual", "cumulative_target", "cumulative_actual", "achievement_percentage", "variance", "performance_status", "data_source", "means_of_verification", "comments", "variance_reason"]
    elif view_mode == "M&E":
        column_names = [x.get("fieldname") for x in base_columns]
    elif view_mode == "Period Performance":
        column_names = ["project", "project_name", "indicator_code", "indicator_name", "unit_of_measure", "aggregation_method", "period_label", "period_start", "period_end", "period_target", "period_actual", "achievement_percentage", "performance_status", "data_quality", "progress_update", "comments"]
    elif view_mode == "Cumulative Performance":
        column_names = ["project", "project_name", "indicator_code", "indicator_name", "unit_of_measure", "aggregation_method", "improvement_direction", "baseline", "overall_target", "period_label", "cumulative_target", "cumulative_actual", "achievement_percentage", "variance", "performance_status", "last_result_date"]
    elif view_mode == "Full":
        column_names = [x.get("fieldname") for x in base_columns]
    else:
        column_names = ["project", "project_name", "project_stage", "result_title", "indicator_code", "indicator_name", "indicator_level", "unit_of_measure", "baseline", "overall_target", "period_label", "period_target", "period_actual", "cumulative_target", "cumulative_actual", "achievement_percentage", "variance", "performance_status", "data_quality", "last_result_date", "comments"]
    columns = []
    for base_column in base_columns:
        if base_column.get("fieldname") in column_names:
            columns.append(base_column)

    indicator_fields = [
        "name", "project", "project_result", "indicator_code", "indicator_name", "indicator_level", "indicator_source",
        "unit_of_measure", "aggregation_method", "improvement_direction", "baseline_value", "life_of_project_target",
        "reporting_frequency", "data_collection_responsible", "data_verification_responsible", "approval_responsible",
        "data_source", "means_of_verification", "latest_approved_period_actual", "approved_cumulative_actual",
        "latest_cumulative_target", "achievement_percentage", "last_reporting_period", "last_reporting_date",
        "latest_data_quality_status", "latest_approved_progress_update", "indicator_performance_status", "status"
    ]
    indicator_filters = {}
    project_values = filters.get("project") or []
    # Scope the secondary Project reads to projects visible to the session.
    project_scope = {"name": ["in", project_values]} if project_values else {}
    readable_projects = frappe.get_list("Project", filters=project_scope, pluck="name", limit_page_length=0)
    indicator_filters["project"] = ["in", readable_projects]
    indicator_values = filters.get("indicator") or []
    if indicator_values:
        indicator_filters["name"] = ["in", indicator_values]
    indicator_type_values = filters.get("indicator_type") or []
    if indicator_type_values:
        indicator_filters["indicator_level"] = ["in", indicator_type_values]
    indicators = frappe.get_list("Project Indicator", filters=indicator_filters, fields=indicator_fields, order_by="project asc, sequence asc, indicator_code asc", limit_page_length=0) if readable_projects else []

    rows = []
    for indicator in indicators:
        project_name = indicator.get("project") or ""
        project = frappe.db.get_value("Project", project_name, ["project_name", "custom_project_stage", "custom_project_manager", "expected_start_date"], as_dict=True) if project_name else None
        project_title = project.get("project_name") if project else ""
        project_stage = project.get("custom_project_stage") if project else ""
        project_start_date = project.get("expected_start_date") if project else None
        manager = project.get("custom_project_manager") if project else ""
        manager_name = frappe.db.get_value("Employee", manager, "employee_name") if manager else ""
        result_title = ""
        result_name = indicator.get("project_result") or ""
        if result_name:
            result_title = frappe.db.get_value("Project Result", result_name, "result_statement") or result_name

        collection_responsible = indicator.get("data_collection_responsible") or ""
        verification_responsible = indicator.get("data_verification_responsible") or ""
        approval_responsible = indicator.get("approval_responsible") or ""
        collection_name = frappe.db.get_value("Employee", collection_responsible, "employee_name") if collection_responsible else ""
        verification_name = frappe.db.get_value("Employee", verification_responsible, "employee_name") if verification_responsible else ""
        approval_name = frappe.db.get_value("Employee", approval_responsible, "employee_name") if approval_responsible else ""

        plans = frappe.get_list(
            "Indicator Target Plan",
            filters={"project": project_name, "indicator": indicator.get("name")},
            fields=["name", "period_type", "period_label", "period_start_date", "period_end_date", "sequence", "period_target", "cumulative_target", "status", "target_scope", "governorate", "district", "implementation_partner", "donor"],
            order_by="period_start_date asc, sequence asc",
            limit_page_length=0
        )

        approved_updates = frappe.get_list(
            "Project Progress Update",
            filters={"project": project_name, "status": "Approved"},
            fields=["name", "reporting_period_label", "period_start_date", "period_end_date", "cutoff_date", "approved_on", "status"],
            order_by="period_end_date asc, approved_on asc",
            limit_page_length=0
        )
        update_names = []
        update_map = {}
        for approved_update in approved_updates:
            update_names.append(approved_update.get("name"))
            update_map[approved_update.get("name")] = approved_update

        result_entries = []
        if update_names:
            result_entries = frappe.get_all(
                "Indicator Result Entry",
                filters={"parent": ["in", update_names], "parenttype": "Project Progress Update", "parentfield": "indicator_result_entries", "indicator": indicator.get("name")},
                fields=["name", "parent", "indicator", "period_target", "cumulative_target", "period_actual", "cumulative_actual", "achievement_percentage", "period_numerator", "period_denominator", "cumulative_numerator", "cumulative_denominator", "data_quality_status", "result_narrative", "variance_reason", "corrective_action", "means_of_verification"],
                order_by="parent asc, idx asc",
                limit_page_length=0
            )

        if not plans:
            plans = [{
                "name": "", "period_label": indicator.get("last_reporting_period") or _("Overall"),
                "period_start_date": None, "period_end_date": indicator.get("last_reporting_date"),
                "period_target": indicator.get("latest_cumulative_target") or indicator.get("life_of_project_target") or 0,
                "cumulative_target": indicator.get("latest_cumulative_target") or indicator.get("life_of_project_target") or 0,
                "status": "Summary"
            }]

        running_target = 0.0
        running_actual = 0.0
        running_count = 0
        for plan in plans:
            period_start = plan.get("period_start_date")
            period_end = plan.get("period_end_date")
            period_target = float(plan.get("period_target") or 0)
            running_target += period_target
            cumulative_target = float(plan.get("cumulative_target") or 0)
            if cumulative_target == 0 and indicator.get("aggregation_method") == "Cumulative Sum":
                cumulative_target = running_target
            elif cumulative_target == 0:
                cumulative_target = period_target

            matching_entries = []
            for result_entry in result_entries:
                update = update_map.get(result_entry.get("parent")) or {}
                update_start = update.get("period_start_date")
                update_end = update.get("period_end_date")
                overlaps = True
                if period_start and update_end and str(update_end) < str(period_start):
                    overlaps = False
                if period_end and update_start and str(update_start) > str(period_end):
                    overlaps = False
                if overlaps:
                    matching_entries.append(result_entry)

            latest_entry = matching_entries[-1] if matching_entries else None
            period_actual = float(latest_entry.get("period_actual") or 0) if latest_entry else 0.0
            cumulative_actual = float(latest_entry.get("cumulative_actual") or 0) if latest_entry else 0.0
            aggregation_method = indicator.get("aggregation_method") or ""
            if not latest_entry:
                if not plan.get("name"):
                    period_actual = float(indicator.get("latest_approved_period_actual") or 0)
                    cumulative_actual = float(indicator.get("approved_cumulative_actual") or 0)
            elif cumulative_actual == 0:
                if aggregation_method == "Cumulative Sum":
                    running_actual += period_actual
                    cumulative_actual = running_actual
                elif aggregation_method == "Average":
                    running_actual += period_actual
                    running_count += 1
                    cumulative_actual = running_actual / running_count if running_count else 0
                else:
                    cumulative_actual = period_actual
            else:
                running_actual = cumulative_actual

            improvement_direction = indicator.get("improvement_direction") or "Higher is Better"
            achievement_percentage = 0.0
            if cumulative_target > 0:
                if improvement_direction == "Lower is Better":
                    achievement_percentage = cumulative_target * 100 / cumulative_actual if cumulative_actual > 0 else 100
                elif improvement_direction == "Maintain":
                    achievement_percentage = 100 - (abs(cumulative_actual - cumulative_target) * 100 / cumulative_target)
                    if achievement_percentage < 0:
                        achievement_percentage = 0
                else:
                    achievement_percentage = cumulative_actual * 100 / cumulative_target
            variance = cumulative_actual - cumulative_target
            performance_status = "Not Assessed"
            if cumulative_target > 0:
                if achievement_percentage >= 110:
                    performance_status = "Exceeded Target"
                elif achievement_percentage >= 100:
                    performance_status = "Target Achieved"
                elif achievement_percentage >= 90:
                    performance_status = "On Track"
                elif achievement_percentage >= 70:
                    performance_status = "At Risk"
                else:
                    performance_status = "Critical"

            update_name = latest_entry.get("parent") if latest_entry else indicator.get("latest_approved_progress_update") or ""
            update = update_map.get(update_name) or {}
            data_quality = latest_entry.get("data_quality_status") if latest_entry else indicator.get("latest_data_quality_status") or "Not Assessed"
            comments = latest_entry.get("result_narrative") if latest_entry else ""
            variance_reason = latest_entry.get("variance_reason") if latest_entry else ""
            corrective_action = latest_entry.get("corrective_action") if latest_entry else ""
            means_of_verification = latest_entry.get("means_of_verification") if latest_entry and latest_entry.get("means_of_verification") else indicator.get("means_of_verification") or ""
            last_result_date = update.get("cutoff_date") or update.get("period_end_date") or indicator.get("last_reporting_date")

            from_date = filters.get("from_date") or ""
            to_date = filters.get("to_date") or ""
            if from_date and period_end and str(period_end) < str(from_date):
                continue
            if to_date and period_start and str(period_start) > str(to_date):
                continue
            status_values = filters.get("performance_status") or []
            if status_values and performance_status not in status_values:
                continue
            quality_values = filters.get("data_quality") or []
            if quality_values and data_quality not in quality_values:
                continue
            if int(filters.get("below_target_only") or 0) == 1 and performance_status not in ["At Risk", "Critical"]:
                continue
            if int(filters.get("not_updated_only") or 0) == 1 and latest_entry:
                continue

            rows.append({
                "project": project_name, "project_name": project_title, "project_stage": project_stage,
                "project_start_date": project_start_date, "project_manager": manager, "project_manager_name": manager_name,
                "result_title": result_title, "indicator_name": indicator.get("name"), "indicator_code": indicator.get("indicator_code"),
                "indicator_statement": indicator.get("indicator_name"), "indicator_level": indicator.get("indicator_level"),
                "indicator_source": indicator.get("indicator_source"), "unit_of_measure": indicator.get("unit_of_measure"),
                "aggregation_method": aggregation_method, "improvement_direction": improvement_direction,
                "baseline": float(indicator.get("baseline_value") or 0), "overall_target": float(indicator.get("life_of_project_target") or 0),
                "period_label": plan.get("period_label") or _("Overall"), "period_start": period_start, "period_end": period_end,
                "period_target": period_target, "period_actual": period_actual, "cumulative_target": cumulative_target,
                "cumulative_actual": cumulative_actual, "achievement_percentage": achievement_percentage, "variance": variance,
                "performance_status": performance_status, "data_quality": data_quality, "progress_update": update_name,
                "last_result_date": last_result_date, "frequency": indicator.get("reporting_frequency"),
                "collection_responsible_name": collection_name, "verification_responsible_name": verification_name,
                "approval_responsible_name": approval_name, "data_source": indicator.get("data_source"),
                "means_of_verification": means_of_verification, "comments": comments, "variance_reason": variance_reason,
                "corrective_action": corrective_action
            })

    if layout_mode in ["Period Matrix", "Cumulative Matrix"]:
        source_rows = rows
        matrix_map = {}
        period_registry = []
        for source_row in source_rows:
            source_date = source_row.get("period_start") or source_row.get("period_end")
            period_label = source_row.get("period_label") or _("Overall")
            sort_value = str(source_row.get("period_start") or source_row.get("period_end") or period_label)
            if period_grouping == "Month" and source_date:
                period_label = str(source_date)[0:7]
                sort_value = period_label
            elif period_grouping == "Quarter" and source_date:
                date_text = str(source_date)
                quarter = int((int(date_text[5:7]) - 1) / 3) + 1
                period_label = date_text[0:4] + " Q" + str(quarter)
                sort_value = date_text[0:4] + "-" + str(quarter)
            elif period_grouping == "Calendar Year" and source_date:
                period_label = str(source_date)[0:4]
                sort_value = period_label
            elif period_grouping == "Project Year" and source_date and source_row.get("project_start_date"):
                date_text = str(source_date)
                start_text = str(source_row.get("project_start_date"))
                date_index = int(date_text[0:4]) * 12 + int(date_text[5:7])
                start_index = int(start_text[0:4]) * 12 + int(start_text[5:7])
                year_number = int((date_index - start_index) / 12) + 1
                if year_number < 1:
                    year_number = 1
                period_label = _("Year") + " " + str(year_number)
                sort_value = str(year_number).zfill(4)

            token = ""
            for char in str(period_label).lower():
                if (char >= "a" and char <= "z") or (char >= "0" and char <= "9"):
                    token += char
                else:
                    token += "_"
            while "__" in token:
                token = token.replace("__", "_")
            token = token.strip("_") or "period"
            registry_value = sort_value + "|||" + period_label + "|||" + token
            if registry_value not in period_registry:
                period_registry.append(registry_value)
            matrix_key = str(source_row.get("project")) + "|||" + str(source_row.get("indicator_name"))
            if matrix_key not in matrix_map:
                matrix_map[matrix_key] = {
                    "project": source_row.get("project"), "project_name": source_row.get("project_name"),
                    "result_title": source_row.get("result_title"), "indicator_code": source_row.get("indicator_code"),
                    "indicator_name": source_row.get("indicator_name"), "indicator_statement": source_row.get("indicator_statement"),
                    "indicator_level": source_row.get("indicator_level"), "unit_of_measure": source_row.get("unit_of_measure"),
                    "aggregation_method": source_row.get("aggregation_method"), "improvement_direction": source_row.get("improvement_direction"),
                    "baseline": source_row.get("baseline"), "overall_target": source_row.get("overall_target"),
                    "frequency": source_row.get("frequency"), "collection_responsible_name": source_row.get("collection_responsible_name"),
                    "verification_responsible_name": source_row.get("verification_responsible_name"),
                    "data_source": source_row.get("data_source"), "means_of_verification": source_row.get("means_of_verification")
                }
            target_value = float(source_row.get("period_target") or 0)
            actual_value = float(source_row.get("period_actual") or 0)
            if layout_mode == "Cumulative Matrix":
                target_value = float(source_row.get("cumulative_target") or 0)
                actual_value = float(source_row.get("cumulative_actual") or 0)
            matrix_row = matrix_map[matrix_key]
            target_key = "p_" + token + "_target"
            actual_key = "p_" + token + "_actual"
            achievement_key = "p_" + token + "_achievement"
            if period_grouping in ["Month", "Quarter", "Calendar Year", "Project Year"] and layout_mode == "Period Matrix":
                matrix_row[target_key] = float(matrix_row.get(target_key) or 0) + target_value
                matrix_row[actual_key] = float(matrix_row.get(actual_key) or 0) + actual_value
            else:
                matrix_row[target_key] = target_value
                matrix_row[actual_key] = actual_value
            matrix_target = float(matrix_row.get(target_key) or 0)
            matrix_actual = float(matrix_row.get(actual_key) or 0)
            matrix_row[achievement_key] = matrix_actual * 100 / matrix_target if matrix_target > 0 else 0

        ordered_periods = []
        for registry_value in period_registry:
            inserted = False
            sort_value = registry_value.split("|||", 1)[0]
            position = 0
            for existing in ordered_periods:
                if sort_value < existing.split("|||", 1)[0]:
                    ordered_periods.insert(position, registry_value)
                    inserted = True
                    break
                position += 1
            if not inserted:
                ordered_periods.append(registry_value)

        columns = [
            {"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 125},
            {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 200},
            {"label": _("Result"), "fieldname": "result_title", "fieldtype": "Data", "width": 180},
            {"label": _("Indicator Code"), "fieldname": "indicator_code", "fieldtype": "Data", "width": 95},
            {"label": _("Indicator"), "fieldname": "indicator_statement", "fieldtype": "Data", "width": 260},
            {"label": _("Unit"), "fieldname": "unit_of_measure", "fieldtype": "Data", "width": 80},
            {"label": _("Aggregation"), "fieldname": "aggregation_method", "fieldtype": "Data", "width": 135},
            {"label": _("Baseline"), "fieldname": "baseline", "fieldtype": "Float", "width": 80},
            {"label": _("LOA Target"), "fieldname": "overall_target", "fieldtype": "Float", "width": 90}
        ]
        for registry_value in ordered_periods:
            parts = registry_value.split("|||")
            label = parts[1]
            token = parts[2]
            if matrix_measure in ["Target and Actual", "Target Only"]:
                columns.append({"label": label + " " + _("Target"), "fieldname": "p_" + token + "_target", "fieldtype": "Float", "width": 100})
            if matrix_measure in ["Target and Actual", "Actual Only"]:
                columns.append({"label": label + " " + _("Actual"), "fieldname": "p_" + token + "_actual", "fieldtype": "Float", "width": 100})
            if matrix_measure in ["Target and Actual", "Achievement %"]:
                columns.append({"label": label + " %", "fieldname": "p_" + token + "_achievement", "fieldtype": "Percent", "width": 85})
        rows = []
        for matrix_key in matrix_map:
            rows.append(matrix_map[matrix_key])

    priority_rows = []
    normal_rows = []
    for row in rows:
        if row.get("performance_status") in ["Critical", "At Risk"]:
            priority_rows.append(row)
        else:
            normal_rows.append(row)
    rows = priority_rows + normal_rows

    total_rows = len(rows)
    achieved = 0
    on_track = 0
    needs_attention = 0
    critical = 0
    not_updated = 0
    total_achievement = 0.0
    achievement_count = 0
    for row in rows:
        status = row.get("performance_status")
        if status in ["Target Achieved", "Exceeded Target"]:
            achieved += 1
        elif status == "On Track":
            on_track += 1
        elif status == "At Risk":
            needs_attention += 1
        elif status == "Critical":
            critical += 1
        if row.get("last_result_date") is None and layout_mode == "Period Rows":
            not_updated += 1
        if float(row.get("cumulative_target") or 0) > 0:
            total_achievement += float(row.get("achievement_percentage") or 0)
            achievement_count += 1
    average_achievement = total_achievement / achievement_count if achievement_count else 0
    report_summary = [
        {"value": total_rows, "indicator": "Blue", "label": _("Indicator Records"), "datatype": "Int"},
        {"value": achieved, "indicator": "Green", "label": _("Achieved / Exceeded"), "datatype": "Int"},
        {"value": on_track, "indicator": "Green", "label": _("On Track"), "datatype": "Int"},
        {"value": needs_attention, "indicator": "Orange", "label": _("At Risk"), "datatype": "Int"},
        {"value": critical, "indicator": "Red", "label": _("Critical"), "datatype": "Int"}
    ]
    if not_updated:
        report_summary.append({"value": not_updated, "indicator": "Orange", "label": _("Not Updated"), "datatype": "Int"})
    if average_achievement > 0:
        report_summary.append({"value": round(average_achievement, 1), "indicator": "Blue", "label": _("Average Achievement"), "datatype": "Percent"})

    chart_by = filters.get("chart_by") or "Performance Status"
    chart_counts = {}
    for row in rows:
        key = row.get("performance_status") or _("Not Assessed")
        if chart_by == "Project": key = row.get("project_name") or row.get("project") or _("Not Specified")
        elif chart_by == "Result": key = row.get("result_title") or _("Not Specified")
        elif chart_by == "Indicator Level": key = row.get("indicator_level") or _("Not Specified")
        elif chart_by == "Data Quality": key = row.get("data_quality") or _("Not Assessed")
        elif chart_by == "Aggregation Method": key = row.get("aggregation_method") or _("Not Specified")
        chart_counts[key] = chart_counts.get(key, 0) + 1
    chart_labels = []
    chart_values = []
    for key in chart_counts:
        chart_labels.append(key)
        chart_values.append(chart_counts[key])
    chart = {"data": {"labels": chart_labels, "datasets": [{"name": _("Indicators"), "values": chart_values}]}, "type": "donut" if chart_by in ["Performance Status", "Data Quality"] else "bar", "height": 320, "colors": ["#2E7D32", "#1565C0", "#F9A825", "#C62828", "#6A1B9A", "#00838F"]}

    message = ""
    if not rows:
        message = _("No indicator performance records match the selected filters. Confirm that Indicator Target Plans exist for the selected indicators.")
    elif layout_mode == "Cumulative Matrix":
        message = _("Cumulative Matrix uses approved Project Progress Updates and the indicator aggregation method. Indicators without approved results show zero actual values.")
    elif layout_mode == "Period Matrix":
        message = _("Period Matrix shows period-specific targets and approved actual results.")

    data = (columns, rows, message, chart, report_summary, 1)
    return finalize_report_result(data or ([], []))
