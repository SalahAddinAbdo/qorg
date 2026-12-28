from datetime import timedelta

import frappe
from frappe.utils import getdate
from .actuals import account_clause


def _settings_and_rules(company, posting_date):
    if not frappe.db.exists("DocType", "Budget Control Settings"):
        return None, []
    settings = frappe.get_single("Budget Control Settings")
    if not settings.use_account_rules:
        return settings, []
    day = getdate(posting_date)
    rules = [
        row for row in settings.account_rules
        if row.enabled and row.company == company
        and (not row.effective_from or getdate(row.effective_from) <= day)
        and (not row.effective_to or getdate(row.effective_to) >= day)
    ]
    return settings, rules


def _account_names(company, rule):
    if frappe.db.get_value("Account", rule.account, "company") != company:
        frappe.throw(f"Account {rule.account} does not belong to company {company}.")
    names = [rule.account]
    if rule.include_descendants:
        bounds = frappe.db.get_value("Account", rule.account, ["lft", "rgt"], as_dict=True)
        if bounds:
            names = frappe.get_all(
                "Account",
                filters={"company": company, "lft": [">=", bounds.lft], "rgt": ["<=", bounds.rgt]},
                pluck="name",
                limit_page_length=0,
            )
    return names


def _rule_applies_to_basis(rule, basis):
    recognition_type = rule.get("recognition_type") or "Expense"
    allowed = {
        "Expense Only": {"Expense", "Other Eligible Cost"},
        "Asset Acquisition": {"Asset Acquisition", "Inventory", "Other Eligible Cost"},
        "Expense and Asset Acquisition": {"Expense", "Asset Acquisition", "Inventory", "Other Eligible Cost"},
    }
    return recognition_type in allowed.get(basis or "Expense Only", {"Expense", "Other Eligible Cost"})

def account_selection(company, posting_date, basis):
    settings, rules = _settings_and_rules(company, posting_date)
    mode = (settings.account_rule_mode if settings and settings.use_account_rules else None) or "Extend Recognition Basis"
    decisions = {}
    for rule in rules:
        if not _rule_applies_to_basis(rule, basis):
            continue
        priority = int(rule.priority or 0)
        for account in _account_names(company, rule):
            current = decisions.get(account)
            candidate = (priority, 1 if rule.action == "Exclude" else 0, rule.action)
            if current is None or candidate[:2] > current[:2]:
                decisions[account] = candidate
    included = {account for account, value in decisions.items() if value[2] == "Include"}
    excluded = {account for account, value in decisions.items() if value[2] == "Exclude"}
    return {
        "enabled": bool(settings and settings.use_account_rules),
        "mode": mode,
        "basis_clause": account_clause(basis),
        "included": sorted(included),
        "excluded": sorted(excluded),
    }


def recognition_windows(company, from_date, to_date, basis):
    """Partition a GL date range at effective rule boundaries.

    Rules apply to each GL posting date, not the end of a report period.
    Disabled historical Accounts remain eligible for configured descendants.
    """
    start, end = getdate(from_date), getdate(to_date)
    if start > end:
        return []
    edges = {start}
    if frappe.db.exists("DocType", "Budget Control Settings"):
        settings = frappe.get_single("Budget Control Settings")
        if settings.use_account_rules:
            for rule in settings.account_rules:
                if not rule.enabled or rule.company != company or not _rule_applies_to_basis(rule, basis):
                    continue
                if rule.effective_from and start < getdate(rule.effective_from) <= end:
                    edges.add(getdate(rule.effective_from))
                if rule.effective_to and start <= getdate(rule.effective_to) < end:
                    edges.add(getdate(rule.effective_to) + timedelta(days=1))
    starts = sorted(edges)
    return [(day, starts[i+1] - timedelta(days=1) if i+1 < len(starts) else end)
            for i, day in enumerate(starts)]
