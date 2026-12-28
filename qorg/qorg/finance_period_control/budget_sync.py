"""Prepare native ERPNext v16 project Budgets (one draft per account/year)."""
import hashlib
import json

import frappe
from frappe import _
from frappe.utils import flt, now_datetime


def _digest(rows):
    return hashlib.sha256(json.dumps(rows, sort_keys=True, separators=(",", ":"), default=str).encode()).hexdigest()


def _sync_key(company, fiscal_year, project, account=None):
    # Keep the original key recognisable for upgrade diagnostics.
    if account is None:
        return f"QORG|{company}|{fiscal_year}|Project|{project}"
    return "QORG|v16|" + _digest([company, fiscal_year, project, account])


def collect_project_budget(project, fiscal_year, permission_type=None):
    company = frappe.db.get_value("Project", project, "company")
    if not company:
        frappe.throw(_("Project must have a Company"))
    rows = frappe.db.sql(
        """select bl.name budget_line, bl.erpnext_account account,
                  pa.currency allocation_currency, bp.name budget_period,
                  case when bp.from_date < fy.year_start_date or bp.to_date > fy.year_end_date
                       or (bp.fiscal_year is not null and bp.fiscal_year != '' and bp.fiscal_year != fy.name)
                       then 1 else 0 end incompatible_period,
                  sum(pa.allocated_amount) amount
           from `tabBudget Line` bl
           inner join `tabBudget Period Allocation` pa on pa.parent=bl.name
               and pa.parenttype='Budget Line' and pa.parentfield='period_allocations'
           inner join `tabBudget Period` bp on bp.name=pa.budget_period
           inner join `tabFiscal Year` fy on fy.name=%s
           where bl.project=%s and bp.company=%s
               and bp.from_date<=fy.year_end_date and bp.to_date>=fy.year_start_date
               and bl.is_group=0 and bl.status='Approved'
           group by bl.name, bl.erpnext_account, pa.currency, bp.name, incompatible_period order by bl.name, bp.name""",
        (fiscal_year, project, company), as_dict=True,
    )
    if permission_type:
        for line in sorted({row.budget_line for row in rows}):
            doc = frappe.get_doc("Budget Line", line)
            doc.check_permission("read")
            if permission_type != "read":
                doc.check_permission(permission_type)
    incompatible = sorted({r.budget_period for r in rows if r.incompatible_period and flt(r.amount)})
    if incompatible:
        frappe.throw(_("Budget Periods cross the selected Fiscal Year or have an inconsistent Fiscal Year: {0}. Split or correct the allocations before synchronization.").format(", ".join(incompatible)))
    missing = [r.budget_line for r in rows if not r.account and flt(r.amount)]
    if missing:
        frappe.throw(_("ERPNext Account is required for Budget Lines: {0}").format(", ".join(sorted(set(missing)))))
    from qorg.qorg.finance_period_control.currency_basis import amount_in_base
    company_currency = frappe.get_cached_value("Company", company, "default_currency")
    totals = {}
    for row in rows:
        if row.account:
            if frappe.db.get_value("Account", row.account, "company") != company:
                frappe.throw(_("Budget Account does not belong to Project Company"))
            line = frappe.get_doc("Budget Line", row.budget_line)
            totals[row.account] = totals.get(row.account, 0) + amount_in_base(
                line, row.amount, row.allocation_currency, company_currency)
    normalized = [{"account": a, "budget_amount": totals[a]} for a in sorted(totals)]
    return company, normalized, rows


def _require_v16_schema():
    meta = frappe.get_meta("Budget")
    required = ("account", "budget_amount", "from_fiscal_year", "to_fiscal_year",
                "budget_start_date", "budget_end_date", "qorg_sync_key", "qorg_managed_budget")
    if any(not meta.has_field(field) for field in required):
        frappe.throw(_("ERPNext v16 Budget schema or synchronization fields are missing. Run migration before synchronizing."))


def _new_revision_key(base):
    # Keep the unique identity of cancelled historical records intact.
    index = 0
    while True:
        key = base if index == 0 else f"{base}|{index}"
        existing = frappe.db.get_value("Budget", {"qorg_sync_key": key}, ["name", "docstatus"], as_dict=True)
        if not existing:
            return key
        if existing.docstatus != 2:
            frappe.throw(_("A managed Budget already uses this synchronization key. Review the existing record."))
        index += 1


def _prepare_plan(company, project, fiscal_year, accounts):
    year = frappe.db.get_value("Fiscal Year", fiscal_year, ["year_start_date", "year_end_date"], as_dict=True)
    if not year or not year.year_start_date or not year.year_end_date:
        frappe.throw(_("A valid Fiscal Year is required."))
    active = frappe.get_all("Budget", filters={
        "company": company, "project": project, "budget_against": "Project",
        "docstatus": ["<", 2], "budget_start_date": ["<=", year.year_end_date],
        "budget_end_date": [">=", year.year_start_date],
    }, fields=["name", "account", "docstatus", "qorg_sync_key", "qorg_managed_budget",
               "from_fiscal_year", "to_fiscal_year", "budget_amount"])
    legacy_key = _sync_key(company, fiscal_year, project)
    if frappe.db.exists("Budget", {"qorg_sync_key": legacy_key, "docstatus": ["<", 2]}):
        frappe.throw(_("A legacy project Budget still exists. Review it before creating account-level Budgets."))
    positive = {row["account"]: row["budget_amount"] for row in accounts if row["budget_amount"] > 0}
    if any(row["budget_amount"] < 0 for row in accounts):
        frappe.throw(_("Negative account budget totals cannot be synchronized."))
    plan = []
    for record in active:
        if record.qorg_managed_budget and record.account not in positive:
            frappe.throw(_("A previously managed Budget has no positive source allocation. Review or cancel it through ERPNext before synchronizing."))
    for account, amount in positive.items():
        details = frappe.db.get_value("Account", account, ["is_group", "company", "report_type"], as_dict=True)
        if not details or details.is_group or details.company != company or details.report_type != "Profit and Loss":
            frappe.throw(_("ERPNext Budget requires a non-group Profit and Loss account in the selected company: {0}").format(account))
        base = _sync_key(company, fiscal_year, project, account)
        matches = [record for record in active if record.account == account]
        if len(matches) > 1:
            frappe.throw(_("Multiple overlapping Budgets exist for an account. Review them before synchronization."))
        if not matches:
            plan.append({"account": account, "budget_amount": amount, "action": "Create Draft",
                         "budget": None, "docstatus": 0, "sync_key": _new_revision_key(base)})
            continue
        record = matches[0]
        key = record.qorg_sync_key or ""
        if (not record.qorg_managed_budget or not (key == base or key.startswith(base + "|"))
                or record.from_fiscal_year != fiscal_year or record.to_fiscal_year != fiscal_year):
            frappe.throw(_("An existing overlapping Budget is not managed by this synchronization. It will not be overwritten."))
        doc = frappe.get_doc("Budget", record.name)
        doc.check_permission("read")
        precision = doc.precision("budget_amount")
        if flt(record.budget_amount, precision) == flt(amount, precision):
            action = "Unchanged"
        elif record.docstatus == 1:
            frappe.throw(_("A submitted Budget differs from the source allocation. Use the standard ERPNext revision or cancellation procedure before synchronizing."))
        else:
            action = "Update Draft"
        plan.append({"account": account, "budget_amount": amount, "action": action,
                     "budget": record.name, "docstatus": record.docstatus, "sync_key": key})
    return plan


def sync_project_budget(project, fiscal_year, dry_run=False):
    _require_v16_schema()
    project_doc = frappe.get_doc("Project", project)
    project_doc.check_permission("read")
    # Serialize QOrg synchronization requests for the same project before
    # reading allocations and planning native records. No manual commit.
    if not dry_run:
        frappe.db.get_value("Project", project, "name", for_update=True)
    company, accounts, source_rows = collect_project_budget(
        project, fiscal_year, permission_type="read" if dry_run else "write")

    plan = _prepare_plan(company, project, fiscal_year, accounts)
    signature = _digest(accounts)
    result = {"status": "Preview" if dry_run else "Synced", "company": company,
              "project": project, "fiscal_year": fiscal_year, "accounts": accounts,
              "currency": frappe.get_cached_value("Company", company, "default_currency"),
              "budgets": plan, "budget": None, "sync_hash": signature}
    if dry_run:
        return result

    # All conflicts are checked before writes. Native validation still runs
    # on every draft, and errors roll back the entire request.
    for row in plan:
        if row["action"] == "Unchanged":
            continue
        if row["action"] == "Create Draft":
            doc = frappe.new_doc("Budget")
            doc.update({
                "company": company, "project": project, "budget_against": "Project",
                "from_fiscal_year": fiscal_year, "to_fiscal_year": fiscal_year,
                "account": row["account"], "budget_amount": row["budget_amount"],
                "distribution_frequency": "Yearly", "distribute_equally": 1,
                "qorg_managed_budget": 1, "qorg_sync_key": row["sync_key"],
                "qorg_last_synced_on": now_datetime(),
            })
            doc.insert()
        else:
            doc = frappe.get_doc("Budget", row["budget"])
            doc.check_permission("write")
            if doc.docstatus != 0:
                frappe.throw(_("Only a draft Budget can be updated by synchronization."))
            doc.budget_amount = row["budget_amount"]
            doc.qorg_last_synced_on = now_datetime()
            doc.save()
        row["budget"] = doc.name

    by_account = {row["account"]: row for row in plan}
    stamp = now_datetime()
    updated_lines = set()
    for row in source_rows:
        if row.budget_line in updated_lines:
            continue
        target = by_account.get(row.account)
        if target:
            budget = target["budget"]
            updated_lines.add(row.budget_line)
            frappe.db.set_value("Budget Line", row.budget_line, {
                "erpnext_budget": budget, "erpnext_sync_status": "Synced",
                "erpnext_sync_hash": signature, "erpnext_synced_on": stamp,
                "erpnext_sync_message": _("Synchronized to {0} ({1}) for {2}").format(
                    budget, _("Submitted") if target["docstatus"] == 1 else _("Draft"), fiscal_year),
            }, update_modified=False)
    if len(plan) == 1:
        result["budget"] = plan[0]["budget"]
    if not plan:
        result["status"] = "Skipped"
        result["message"] = _("No positive approved period allocations to synchronize.")
    return result


@frappe.whitelist()
def preview_project_budget(project, fiscal_year):
    frappe.has_permission("Budget", "read", throw=True)
    return sync_project_budget(project, fiscal_year, True)


@frappe.whitelist(methods=["POST"])
def sync(project, fiscal_year):
    frappe.has_permission("Budget", "write", throw=True)
    return sync_project_budget(project, fiscal_year, False)


def mark_unsynced(doc, method=None):
    if doc.is_group:
        return
    if doc.get("erpnext_sync_status") == "Synced":
        frappe.db.set_value("Budget Line", doc.name, {
            "erpnext_sync_status": "Not Synced",
            "erpnext_sync_message": "Budget Line changed after last sync",
        }, update_modified=False)
