"""Standard, read-only Frappe Script Report; no Server Script configuration required."""
from __future__ import annotations

import frappe
from frappe import _
from qorg.qorg.project_management.report_link_titles import finalize_report_result
from qorg.qorg.enterprise_foundation.report_security import visible_companies
from qorg.qorg.employee_mobility.report_utils import values


def execute(filters=None):
    filters = filters or {}
    qorg_allowed_companies = visible_companies(values(filters.get("company")))
    # Project Budget Performance v2.3 - Dynamic Controlled Assets
    # Actual expenditure is read live from submitted, non-cancelled GL Entries linked to Budget Line.

    filters = filters or {}
    view_mode = filters.get("view_mode") or "Executive Budget"
    from_date = filters.get("from_date") or "1900-01-01"
    to_date = filters.get("to_date") or frappe.utils.nowdate()
    under_utilized_threshold = float(filters.get("under_utilized_threshold") or 70)
    over_budget_only = int(filters.get("over_budget_only") or 0)
    attention_only = int(filters.get("attention_only") or 0)
    include_asset_expenses = int(filters.get("include_asset_expenses") or 0)
    selected_asset_accounts = filters.get("asset_accounts") or []
    if selected_asset_accounts and isinstance(selected_asset_accounts, str):
        selected_asset_accounts = [selected_asset_accounts]
    clean_selected_asset_accounts = []
    seen_selected_asset_accounts = set()
    for selected_asset_account in selected_asset_accounts:
        if selected_asset_account and selected_asset_account not in seen_selected_asset_accounts:
            seen_selected_asset_accounts.add(selected_asset_account)
            clean_selected_asset_accounts.append(selected_asset_account)
    selected_asset_accounts = clean_selected_asset_accounts
    if include_asset_expenses == 1 and not selected_asset_accounts:
        frappe.throw(_("Select at least one Asset Account Group / Account when Include Selected Asset Accounts is enabled."))
    if from_date > to_date:
        frappe.throw(_("From Date cannot be later than To Date."))

    base_columns = [
        {"label": _("Project"), "fieldname": "project", "fieldtype": "Link", "options": "Project", "width": 125},
        {"label": _("Project Name"), "fieldname": "project_name", "fieldtype": "Data", "width": 210},
        {"label": _("Stage"), "fieldname": "project_stage", "fieldtype": "Data", "width": 130},
        {"label": _("Project Manager"), "fieldname": "project_manager_name", "fieldtype": "Data", "width": 145},
        {"label": _("Donor(s)"), "fieldname": "donor_display", "fieldtype": "Data", "width": 175},
        {"label": _("Sector(s)"), "fieldname": "sector_display", "fieldtype": "Data", "width": 155},
        {"label": _("Partner(s)"), "fieldname": "partner_display", "fieldtype": "Data", "width": 175},
        {"label": _("Currency"), "fieldname": "currency", "fieldtype": "Link", "options": "Currency", "width": 85},
        {"label": _("Approved Funding"), "fieldname": "approved_funding", "fieldtype": "Currency", "options": "currency", "width": 135},
        {"label": _("Original Budget"), "fieldname": "original_budget", "fieldtype": "Currency", "options": "currency", "width": 125},
        {"label": _("Approved Changes"), "fieldname": "approved_changes", "fieldtype": "Currency", "options": "currency", "width": 125},
        {"label": _("Current Budget"), "fieldname": "current_budget", "fieldtype": "Currency", "options": "currency", "width": 125},
        {"label": _("Actual Expense"), "fieldname": "actual_expense", "fieldtype": "Currency", "options": "currency", "width": 125},
        {"label": _("Expense Accounts Actual"), "fieldname": "expense_account_actual", "fieldtype": "Currency", "options": "currency", "width": 155},
        {"label": _("Selected Asset Actual"), "fieldname": "asset_account_actual", "fieldtype": "Currency", "options": "currency", "width": 145},
        {"label": _("Available Balance"), "fieldname": "available_balance", "fieldtype": "Currency", "options": "currency", "width": 130},
        {"label": _("Utilization"), "fieldname": "utilization_percentage", "fieldtype": "Percent", "width": 100},
        {"label": _("Financial Status"), "fieldname": "financial_status", "fieldtype": "Data", "width": 135},
        {"label": _("Funding Variance"), "fieldname": "funding_variance", "fieldtype": "Currency", "options": "currency", "width": 125},
        {"label": _("Funding Coverage"), "fieldname": "funding_coverage", "fieldtype": "Percent", "width": 110},
        {"label": _("Sector Allocation"), "fieldname": "sector_allocation", "fieldtype": "Currency", "options": "currency", "width": 135},
        {"label": _("Sector Allocation %"), "fieldname": "sector_allocation_percentage", "fieldtype": "Percent", "width": 125},
        {"label": _("Partner Allocation"), "fieldname": "partner_allocation", "fieldtype": "Currency", "options": "currency", "width": 135},
        {"label": _("Partner Allocation %"), "fieldname": "partner_allocation_percentage", "fieldtype": "Percent", "width": 125},
        {"label": _("Direct Implementation"), "fieldname": "direct_implementation", "fieldtype": "Currency", "options": "currency", "width": 145},
        {"label": _("Unallocated Budget"), "fieldname": "unallocated_budget", "fieldtype": "Currency", "options": "currency", "width": 135},
        {"label": _("Sector Allocation Status"), "fieldname": "sector_allocation_status", "fieldtype": "Data", "width": 150},
        {"label": _("Partner Allocation Status"), "fieldname": "partner_allocation_status", "fieldtype": "Data", "width": 155},
        {"label": _("Open Budget Changes"), "fieldname": "open_budget_changes", "fieldtype": "Int", "width": 130},
        {"label": _("Budget Attention"), "fieldname": "budget_attention", "fieldtype": "Data", "width": 245},
        {"label": _("Budget Line"), "fieldname": "budget_line", "fieldtype": "Link", "options": "Budget Line", "width": 125},
        {"label": _("Budget Item"), "fieldname": "budget_item", "fieldtype": "Data", "width": 220},
        {"label": _("Parent Budget Line"), "fieldname": "parent_budget_line", "fieldtype": "Link", "options": "Budget Line", "width": 140},
        {"label": _("Group"), "fieldname": "is_group", "fieldtype": "Check", "width": 70},
        {"label": _("Budget Line Status"), "fieldname": "budget_line_status", "fieldtype": "Data", "width": 120},
        {"label": _("Budget Line Amount"), "fieldname": "budget_line_amount", "fieldtype": "Currency", "options": "currency", "width": 135},
        {"label": _("Line Actual"), "fieldname": "line_actual", "fieldtype": "Currency", "options": "currency", "width": 120},
        {"label": _("Line Balance"), "fieldname": "line_balance", "fieldtype": "Currency", "options": "currency", "width": 120},
        {"label": _("Line Utilization"), "fieldname": "line_utilization", "fieldtype": "Percent", "width": 105},
        {"label": _("Budget Share"), "fieldname": "budget_share", "fieldtype": "Percent", "width": 100}
    ]

    if view_mode == "Budget Tree":
        column_names = ["project", "project_name", "currency", "budget_line", "budget_item", "parent_budget_line", "is_group", "budget_line_status", "budget_line_amount", "line_actual", "line_balance", "line_utilization", "budget_share"]
    elif view_mode == "Donor Budget":
        column_names = ["project", "project_name", "project_stage", "donor_display", "currency", "approved_funding", "current_budget", "actual_expense", "expense_account_actual", "asset_account_actual", "available_balance", "utilization_percentage", "financial_status", "funding_variance", "funding_coverage", "open_budget_changes", "budget_attention"]
    elif view_mode == "Sector Allocation":
        column_names = ["project", "project_name", "sector_display", "currency", "current_budget", "sector_allocation", "sector_allocation_percentage", "unallocated_budget", "sector_allocation_status", "budget_attention"]
    elif view_mode == "Partner Allocation":
        column_names = ["project", "project_name", "partner_display", "currency", "current_budget", "partner_allocation", "partner_allocation_percentage", "direct_implementation", "partner_allocation_status", "budget_attention"]
    elif view_mode == "Change Analysis":
        column_names = ["project", "project_name", "currency", "original_budget", "approved_changes", "current_budget", "actual_expense", "expense_account_actual", "asset_account_actual", "available_balance", "utilization_percentage", "open_budget_changes", "budget_attention"]
    elif view_mode == "Full":
        column_names = [x.get("fieldname") for x in base_columns]
    else:
        column_names = ["project", "project_name", "project_stage", "project_manager_name", "donor_display", "sector_display", "currency", "approved_funding", "current_budget", "actual_expense", "expense_account_actual", "asset_account_actual", "available_balance", "utilization_percentage", "financial_status", "funding_variance", "funding_coverage", "sector_allocation_percentage", "partner_allocation_percentage", "unallocated_budget", "open_budget_changes", "budget_attention"]
    columns = []
    for base_column in base_columns:
        if base_column.get("fieldname") in column_names:
            columns.append(base_column)

    project_meta = frappe.get_meta("Project")
    project_fields = ["name", "project_name", "status", "company"]
    for fieldname in ["custom_project_stage", "custom_project_manager", "custom_project_currency", "custom_approved_funding_amount", "custom_current_implementation_budget", "custom_total_sector_budget", "custom_unallocated_sector_budget", "custom_sector_budget_allocation_status", "custom_total_partner_allocation", "custom_partner_allocation_percentage", "custom_direct_implementation_amount", "custom_budget_allocation_status"]:
        if project_meta.has_field(fieldname):
            project_fields.append(fieldname)
    project_filters = {}
    project_values = filters.get("project") or []
    if project_values:
        project_filters["name"] = ["in", project_values]
    stage_values = filters.get("project_stage") or []
    if stage_values and project_meta.has_field("custom_project_stage"):
        project_filters["custom_project_stage"] = ["in", stage_values]
    manager_values = filters.get("project_manager") or []
    if manager_values and project_meta.has_field("custom_project_manager"):
        project_filters["custom_project_manager"] = ["in", manager_values]
    company_values = filters.get("company") or []
    if company_values:
        project_filters["company"] = ["in", company_values]
    currency_values = filters.get("currency") or []
    if currency_values and project_meta.has_field("custom_project_currency"):
        project_filters["custom_project_currency"] = ["in", currency_values]
    project_filters["company"] = ["in", qorg_allowed_companies]
    projects = frappe.get_list("Project", filters=project_filters, fields=project_fields, order_by="project_name asc", limit_page_length=0) if qorg_allowed_companies else []

    budget_meta = frappe.get_meta("Budget Line") if frappe.db.exists("DocType", "Budget Line") else None

    # Expand selected Asset groups to enabled leaf Asset accounts for the selected companies.
    asset_leaf_accounts_by_company = {}
    if include_asset_expenses == 1 and selected_asset_accounts:
        selected_asset_rows = frappe.db.sql("""
        SELECT name, company, lft, rgt
        FROM `tabAccount`
        WHERE name IN %(selected_accounts)s
          AND root_type = 'Asset'
          AND disabled = 0
    """, {"selected_accounts": tuple(selected_asset_accounts)}, as_dict=1)
        for selected_asset_row in selected_asset_rows:
            company_name = selected_asset_row.get("company")
            if company_name not in asset_leaf_accounts_by_company:
                asset_leaf_accounts_by_company[company_name] = []
            asset_descendants = frappe.db.sql("""
            SELECT name
            FROM `tabAccount`
            WHERE company = %(company)s
              AND root_type = 'Asset'
              AND disabled = 0
              AND is_group = 0
              AND lft >= %(lft)s
              AND rgt <= %(rgt)s
            ORDER BY lft
        """, {"company": company_name, "lft": selected_asset_row.get("lft"), "rgt": selected_asset_row.get("rgt")}, as_dict=1)
            for asset_descendant in asset_descendants:
                account_name = asset_descendant.get("name")
                if account_name and account_name not in asset_leaf_accounts_by_company[company_name]:
                    asset_leaf_accounts_by_company[company_name].append(account_name)
    if include_asset_expenses == 1 and selected_asset_accounts:
        resolved_asset_account_count = 0
        for company_name in asset_leaf_accounts_by_company:
            resolved_asset_account_count = resolved_asset_account_count + len(asset_leaf_accounts_by_company.get(company_name) or [])
        if resolved_asset_account_count == 0:
            frappe.throw(_("The selected Asset accounts do not contain any enabled non-group Asset ledger accounts."))

    rows = []
    for project in projects:
        project_name = project.get("name")
        manager = project.get("custom_project_manager") or ""
        manager_name = frappe.db.get_value("Employee", manager, "employee_name") if manager else ""
        currency = project.get("custom_project_currency") or ""

        funding_rows = frappe.get_all("Project Funding Source", filters={"parent": project_name, "parenttype": "Project"}, fields=["donor", "is_primary_donor", "funding_status", "approved_amount_project_currency"], order_by="idx asc", limit_page_length=0)
        donors = []
        primary_donor = ""
        approved_from_rows = 0.0
        for funding_row in funding_rows:
            donor = funding_row.get("donor") or ""
            if donor and donor not in donors:
                donors.append(donor)
            if int(funding_row.get("is_primary_donor") or 0) == 1:
                primary_donor = donor
            if funding_row.get("funding_status") in ["Approved", "Partially Approved"]:
                approved_from_rows += float(funding_row.get("approved_amount_project_currency") or 0)
        if not primary_donor and donors:
            primary_donor = donors[0]
        donor_filter = filters.get("donor") or []
        if donor_filter:
            matched = False
            for value in donor_filter:
                if value in donors:
                    matched = True
            if not matched:
                continue

        sector_rows = frappe.get_all("Project Sector", filters={"parent": project_name, "parenttype": "Project"}, fields=["sector", "is_primary_sector", "sector_budget"], order_by="idx asc", limit_page_length=0)
        sectors = []
        primary_sector = ""
        sector_allocation = 0.0
        for sector_row in sector_rows:
            sector = sector_row.get("sector") or ""
            if sector and sector not in sectors:
                sectors.append(sector)
            if int(sector_row.get("is_primary_sector") or 0) == 1:
                primary_sector = sector
            sector_allocation += float(sector_row.get("sector_budget") or 0)
        if not primary_sector and sectors:
            primary_sector = sectors[0]
        sector_filter = filters.get("sector") or []
        if sector_filter:
            matched = False
            for value in sector_filter:
                if value in sectors:
                    matched = True
            if not matched:
                continue

        partner_rows = frappe.get_all("Project Partner", filters={"parent": project_name, "parenttype": "Project"}, fields=["partner", "is_lead_partner", "allocated_amount_project_currency"], order_by="idx asc", limit_page_length=0)
        partners = []
        lead_partner = ""
        partner_allocation = 0.0
        for partner_row in partner_rows:
            partner = partner_row.get("partner") or ""
            if partner and partner not in partners:
                partners.append(partner)
            if int(partner_row.get("is_lead_partner") or 0) == 1:
                lead_partner = partner
            partner_allocation += float(partner_row.get("allocated_amount_project_currency") or 0)
        if not lead_partner and partners:
            lead_partner = partners[0]
        partner_filter = filters.get("implementing_partner") or []
        if partner_filter:
            matched = False
            for value in partner_filter:
                if value in partners:
                    matched = True
            if not matched:
                continue

        donor_display = primary_donor if (filters.get("donor_display_mode") or "Primary") == "Primary" else ", ".join(donors)
        sector_display = primary_sector if (filters.get("sector_display_mode") or "Primary") == "Primary" else ", ".join(sectors)
        partner_display = lead_partner if (filters.get("partner_display_mode") or "All") == "Primary" else ", ".join(partners)

        approved_funding = float(project.get("custom_approved_funding_amount") or approved_from_rows or 0)
        current_budget = float(project.get("custom_current_implementation_budget") or 0)
        original_budget = 0.0
        root_lines = []
        all_lines = []
        if budget_meta:
            budget_fields = ["name"]
            for fieldname in ["name1", "parent_budget_line", "line_cost", "currency", "is_group", "status", "project"]:
                if budget_meta.has_field(fieldname):
                    budget_fields.append(fieldname)
            all_lines = frappe.get_list("Budget Line", filters={"project": project_name}, fields=budget_fields, order_by="parent_budget_line asc, name asc", limit_page_length=0)
            for budget_line in all_lines:
                if not budget_line.get("parent_budget_line"):
                    root_lines.append(budget_line)
            if len(root_lines) == 1:
                original_budget = float(root_lines[0].get("line_cost") or 0)
            elif root_lines:
                for root_line in root_lines:
                    original_budget += float(root_line.get("line_cost") or 0)
        if current_budget == 0:
            current_budget = original_budget

        # Live accounting actuals. All Expense accounts are included.
        # Asset accounts are included only when enabled and explicitly selected.
        actual_by_line = {}
        project_expense_account_actual = 0.0
        project_asset_account_actual = 0.0
        project_actual_expense = 0.0
        budget_line_names = []
        for budget_line in all_lines:
            if budget_line.get("name"):
                budget_line_names.append(budget_line.get("name"))
        if budget_line_names:
            company_name = project.get("company")
            selected_asset_leaf_accounts = asset_leaf_accounts_by_company.get(company_name) or []
            gl_filters = {"company": company_name, "from_date": from_date, "to_date": to_date, "budget_lines": tuple(budget_line_names)}
            actual_rows = []
            if include_asset_expenses == 1 and selected_asset_leaf_accounts:
                gl_filters["asset_accounts"] = tuple(selected_asset_leaf_accounts)
                actual_rows = frappe.db.sql("""
                SELECT gle.budget_line, acc.root_type, SUM(gle.debit - gle.credit) AS actual_amount
                FROM `tabGL Entry` gle
                INNER JOIN `tabAccount` acc ON acc.name = gle.account
                WHERE gle.docstatus = 1
                  AND gle.is_cancelled = 0
                  AND gle.company = %(company)s
                  AND acc.company = %(company)s
                  AND gle.posting_date BETWEEN %(from_date)s AND %(to_date)s
                  AND gle.budget_line IN %(budget_lines)s
                  AND (acc.root_type = 'Expense' OR gle.account IN %(asset_accounts)s)
                GROUP BY gle.budget_line, acc.root_type
            """, gl_filters, as_dict=1)
            else:
                actual_rows = frappe.db.sql("""
                SELECT gle.budget_line, acc.root_type, SUM(gle.debit - gle.credit) AS actual_amount
                FROM `tabGL Entry` gle
                INNER JOIN `tabAccount` acc ON acc.name = gle.account
                WHERE gle.docstatus = 1
                  AND gle.is_cancelled = 0
                  AND gle.company = %(company)s
                  AND acc.company = %(company)s
                  AND gle.posting_date BETWEEN %(from_date)s AND %(to_date)s
                  AND gle.budget_line IN %(budget_lines)s
                  AND acc.root_type = 'Expense'
                GROUP BY gle.budget_line, acc.root_type
            """, gl_filters, as_dict=1)
            for actual_row in actual_rows:
                line_name = actual_row.get("budget_line")
                actual_value = float(actual_row.get("actual_amount") or 0)
                actual_by_line[line_name] = float(actual_by_line.get(line_name, 0) or 0) + actual_value
                if actual_row.get("root_type") == "Asset":
                    project_asset_account_actual = project_asset_account_actual + actual_value
                else:
                    project_expense_account_actual = project_expense_account_actual + actual_value
                project_actual_expense = project_actual_expense + actual_value

        available_balance = current_budget - project_actual_expense
        utilization_percentage = project_actual_expense * 100 / current_budget if current_budget else 0
        financial_status = "Not Assessed"
        if current_budget == 0 and project_actual_expense > 0:
            financial_status = "Unbudgeted Expense"
        elif utilization_percentage > 100:
            financial_status = "Over Budget"
        elif utilization_percentage >= 100:
            financial_status = "Fully Utilized"
        elif utilization_percentage < under_utilized_threshold:
            financial_status = "Under Utilized"
        else:
            financial_status = "Within Budget"

        approved_changes = current_budget - original_budget if original_budget else 0.0
        approved_change_sum = 0.0
        open_budget_changes = 0
        if frappe.db.exists("DocType", "Project Change Request"):
            change_meta = frappe.get_meta("Project Change Request")
            change_fields = ["name", "docstatus"]
            for fieldname in ["status", "change_category", "budget_change_amount", "implementation_status"]:
                if change_meta.has_field(fieldname):
                    change_fields.append(fieldname)
            changes = frappe.get_list("Project Change Request", filters={"project": project_name}, fields=change_fields, limit_page_length=0)
            for change in changes:
                category = change.get("change_category") or ""
                if category in ["Project Budget", "Budget Reallocation", "Budget Change"]:
                    if int(change.get("docstatus") or 0) == 1 or change.get("status") == "Approved":
                        approved_change_sum += float(change.get("budget_change_amount") or 0)
                    if change.get("implementation_status") in ["Not Started", "In Progress", "Implementation Failed"]:
                        open_budget_changes += 1
        if approved_change_sum != 0:
            approved_changes = approved_change_sum

        sector_allocation_value = float(project.get("custom_total_sector_budget") or sector_allocation or 0)
        partner_allocation_value = float(project.get("custom_total_partner_allocation") or partner_allocation or 0)
        direct_implementation = float(project.get("custom_direct_implementation_amount") or 0)
        if direct_implementation == 0 and current_budget > 0:
            direct_implementation = max(current_budget - partner_allocation_value, 0)
        unallocated_budget = float(project.get("custom_unallocated_sector_budget") or 0)
        if unallocated_budget == 0 and current_budget > 0:
            unallocated_budget = max(current_budget - sector_allocation_value, 0)
        sector_percentage = sector_allocation_value * 100 / current_budget if current_budget else 0
        partner_percentage = partner_allocation_value * 100 / current_budget if current_budget else 0
        funding_variance = approved_funding - current_budget
        funding_coverage = approved_funding * 100 / current_budget if current_budget else 0
        sector_status = project.get("custom_sector_budget_allocation_status") or "Not Assessed"
        partner_status = project.get("custom_budget_allocation_status") or "Not Assessed"

        attention = []
        if current_budget > approved_funding and approved_funding > 0:
            attention.append(_("Budget exceeds approved funding"))
        if sector_status in ["Over-Allocated", "Partially Allocated", "Not Allocated"]:
            attention.append(_("Sector allocation: ") + sector_status)
        if partner_status == "Over-Allocated":
            attention.append(_("Partner allocation is over budget"))
        if open_budget_changes:
            attention.append(str(open_budget_changes) + " " + _("open budget changes"))
        if current_budget == 0:
            attention.append(_("Current budget not available"))
        if include_asset_expenses == 1 and not selected_asset_accounts:
            attention.append(_("Asset inclusion enabled without selected Asset accounts"))
        if financial_status in ["Over Budget", "Unbudgeted Expense"]:
            attention.append(_(financial_status))
        elif financial_status == "Under Utilized":
            attention.append(_("Under-utilized below ") + str(under_utilized_threshold) + "%")

        summary_row = {
            "project": project_name, "project_name": project.get("project_name"), "project_stage": project.get("custom_project_stage") or project.get("status"),
            "project_manager": manager, "project_manager_name": manager_name, "all_donors": "|||".join(donors), "all_sectors": "|||".join(sectors), "all_partners": "|||".join(partners),
            "primary_donor": primary_donor, "primary_sector": primary_sector, "lead_partner": lead_partner,
            "donor_display": donor_display, "sector_display": sector_display, "partner_display": partner_display,
            "currency": currency, "approved_funding": approved_funding, "original_budget": original_budget, "approved_changes": approved_changes,
            "current_budget": current_budget, "actual_expense": project_actual_expense,
            "expense_account_actual": project_expense_account_actual, "asset_account_actual": project_asset_account_actual,
            "available_balance": available_balance,
            "utilization_percentage": utilization_percentage, "financial_status": financial_status, "funding_variance": funding_variance, "funding_coverage": funding_coverage,
            "sector_allocation": sector_allocation_value, "sector_allocation_percentage": sector_percentage,
            "partner_allocation": partner_allocation_value, "partner_allocation_percentage": partner_percentage,
            "direct_implementation": direct_implementation, "unallocated_budget": unallocated_budget,
            "sector_allocation_status": sector_status, "partner_allocation_status": partner_status,
            "open_budget_changes": open_budget_changes, "budget_attention": "; ".join(attention)
        }

        if attention_only == 1 and not summary_row.get("budget_attention"):
            continue
        if over_budget_only == 1 and financial_status not in ["Over Budget", "Unbudgeted Expense"]:
            continue

        if view_mode == "Budget Tree":
            # Roll actuals upward from children to groups.
            rolled_actual = {}
            for budget_line in all_lines:
                rolled_actual[budget_line.get("name")] = float(actual_by_line.get(budget_line.get("name"), 0) or 0)
            for budget_line in all_lines[::-1]:
                parent_name = budget_line.get("parent_budget_line")
                if parent_name:
                    rolled_actual[parent_name] = float(rolled_actual.get(parent_name, 0) or 0) + float(rolled_actual.get(budget_line.get("name"), 0) or 0)
            for budget_line in all_lines:
                line_amount = float(budget_line.get("line_cost") or 0)
                tree_row = {}
                for key in summary_row:
                    tree_row[key] = summary_row[key]
                tree_row["budget_line"] = budget_line.get("name")
                tree_row["budget_item"] = budget_line.get("name1") or budget_line.get("name")
                tree_row["parent_budget_line"] = budget_line.get("parent_budget_line")
                tree_row["is_group"] = int(budget_line.get("is_group") or 0)
                tree_row["budget_line_status"] = budget_line.get("status") or ""
                tree_row["budget_line_amount"] = line_amount
                tree_row["line_actual"] = float(rolled_actual.get(budget_line.get("name"), 0) or 0)
                tree_row["line_balance"] = line_amount - tree_row.get("line_actual")
                tree_row["line_utilization"] = tree_row.get("line_actual") * 100 / line_amount if line_amount else 0
                tree_row["budget_share"] = line_amount * 100 / current_budget if current_budget else 0
                rows.append(tree_row)
        else:
            rows.append(summary_row)

    attention_rows = []
    normal_rows = []
    for row in rows:
        if row.get("budget_attention"):
            attention_rows.append(row)
        else:
            normal_rows.append(row)
    rows = attention_rows + normal_rows

    total_projects = len(rows) if view_mode != "Budget Tree" else 0
    if view_mode == "Budget Tree":
        distinct_projects = []
        for row in rows:
            if row.get("project") not in distinct_projects:
                distinct_projects.append(row.get("project"))
        total_projects = len(distinct_projects)
    total_current_budget = 0.0
    total_actual_expense = 0.0
    total_expense_account_actual = 0.0
    total_asset_account_actual = 0.0
    total_approved_funding = 0.0
    total_unallocated = 0.0
    attention_count = 0
    currencies = []
    seen_projects = []
    for row in rows:
        if row.get("project") in seen_projects:
            continue
        seen_projects.append(row.get("project"))
        total_current_budget += float(row.get("current_budget") or 0)
        total_actual_expense += float(row.get("actual_expense") or 0)
        total_expense_account_actual += float(row.get("expense_account_actual") or 0)
        total_asset_account_actual += float(row.get("asset_account_actual") or 0)
        total_approved_funding += float(row.get("approved_funding") or 0)
        total_unallocated += float(row.get("unallocated_budget") or 0)
        if row.get("budget_attention"):
            attention_count += 1
        if row.get("currency") and row.get("currency") not in currencies:
            currencies.append(row.get("currency"))
    report_summary = [
        {"value": total_projects, "indicator": "Blue", "label": _("Projects"), "datatype": "Int"},
        {"value": attention_count, "indicator": "Red" if attention_count else "Green", "label": _("Need Attention"), "datatype": "Int"},
        {"value": total_unallocated, "indicator": "Orange" if total_unallocated else "Green", "label": _("Unallocated Budget"), "datatype": "Currency", "currency": currencies[0] if len(currencies) == 1 else ""}
    ]
    if len(currencies) == 1:
        report_summary.append({"value": total_approved_funding, "indicator": "Blue", "label": _("Approved Funding") + " (" + currencies[0] + ")", "datatype": "Currency", "currency": currencies[0]})
        report_summary.append({"value": total_current_budget, "indicator": "Blue", "label": _("Current Budget") + " (" + currencies[0] + ")", "datatype": "Currency", "currency": currencies[0]})
        report_summary.append({"value": total_actual_expense, "indicator": "Blue", "label": _("Total Actual") + " (" + currencies[0] + ")", "datatype": "Currency", "currency": currencies[0]})
        report_summary.append({"value": total_expense_account_actual, "indicator": "Blue", "label": _("Expense Accounts Actual") + " (" + currencies[0] + ")", "datatype": "Currency", "currency": currencies[0]})
        if include_asset_expenses == 1 and selected_asset_accounts:
            report_summary.append({"value": total_asset_account_actual, "indicator": "Blue", "label": _("Selected Asset Actual") + " (" + currencies[0] + ")", "datatype": "Currency", "currency": currencies[0]})
        report_summary.append({"value": total_current_budget - total_actual_expense, "indicator": "Red" if total_actual_expense > total_current_budget else "Green", "label": _("Available Balance") + " (" + currencies[0] + ")", "datatype": "Currency", "currency": currencies[0]})

    chart_by = filters.get("chart_by") or "Allocation Status"
    chart_counts = {}
    for row in rows:
        if view_mode == "Budget Tree" and int(row.get("is_group") or 0) == 1:
            continue
        key = row.get("sector_allocation_status") or _("Not Assessed")
        if chart_by == "Funding Coverage":
            coverage = float(row.get("funding_coverage") or 0)
            key = _("Fully Covered") if coverage >= 100 else (_("Partially Covered") if coverage > 0 else _("Not Funded"))
        elif chart_by == "Project":
            key = row.get("project_name") or row.get("project")
        elif chart_by == "Donor":
            key = row.get("primary_donor") or _("Not Specified")
        elif chart_by == "Sector":
            key = row.get("primary_sector") or _("Not Specified")
        chart_counts[key] = chart_counts.get(key, 0) + 1
    chart_labels=[]
    chart_values=[]
    for key in chart_counts:
        chart_labels.append(key)
        chart_values.append(chart_counts[key])
    chart={"data":{"labels":chart_labels,"datasets":[{"name":_("Projects"),"values":chart_values}]},"type":"donut" if chart_by in ["Allocation Status","Funding Coverage"] else "bar","height":320,"colors":["#1565C0","#2E7D32","#F9A825","#C62828","#6A1B9A","#00838F"]}
    message = ""
    if not rows:
        message = _("No budget records match the selected filters.")
    elif len(currencies) > 1:
        message = _("Multiple currencies are present. Portfolio monetary totals are intentionally excluded. Use the Currency filter for comparable totals.")
    else:
        if include_asset_expenses == 1 and selected_asset_accounts:
            message = _("Actuals include all Expense accounts plus enabled leaf Asset accounts under the selected Asset groups/accounts. Expense and selected Asset actuals are shown separately and combined in Total Actual.")
        else:
            message = _("Actuals include all Expense accounts only. Enable and select Asset accounts when eligible project asset purchases must also be included.")
    data=(columns,rows,message,chart,report_summary,1)
    return finalize_report_result(data or ([], []))
