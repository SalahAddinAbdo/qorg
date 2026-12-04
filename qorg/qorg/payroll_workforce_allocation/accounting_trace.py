"""Deterministic, policy-controlled accounting trace and GL aggregation."""
from __future__ import annotations

import json
from collections import defaultdict
from frappe.utils import flt
from .utils import stable_hash

DIMENSION_FIELDS = ("project", "cost_center", "funding_agreement", "budget_line", "funding_type")
DETAIL_LEVELS = {"Account and Dimensions", "Salary Component", "Employee", "Employee and Salary Component"}


def row_dimensions(row):
    values = {field: row.get(field) for field in DIMENSION_FIELDS if row.get(field)}
    try:
        snapshot = json.loads(row.get("dimension_snapshot") or "{}")
        if isinstance(snapshot, dict): values.update({k: v for k, v in snapshot.items() if v})
    except (TypeError, ValueError, json.JSONDecodeError):
        pass
    return values


def posting_role(row):
    classification = row.get("component_classification") or row.get("component_category")
    return {
        "Employer Contribution": "Employer Contribution",
        "Employee Deduction": "Employee Deduction",
        "Statutory Liability": "Liability",
        "Balance Sheet Deduction": "Liability",
    }.get(classification, "Cost")


def gl_group_values(account, row, detail_level="Salary Component", source_account=None):
    level = detail_level if detail_level in DETAIL_LEVELS else "Salary Component"
    values = {
        "account": account,
        "source_account": source_account or row.get("source_account") or account,
        "dimensions": row_dimensions(row),
        "party_type": row.get("party_type"),
        "party": row.get("party"),
        "posting_role": row.get("posting_role") or posting_role(row),
    }
    if level in ("Salary Component", "Employee and Salary Component"):
        values["salary_component"] = row.get("salary_component")
        values["component_classification"] = row.get("component_classification") or row.get("component_category")
    if level in ("Employee", "Employee and Salary Component"):
        values["employee"] = row.get("employee")
        values["salary_slip"] = row.get("salary_slip")
    return values


def gl_group_key(account, row, detail_level="Salary Component", source_account=None):
    return stable_hash(gl_group_values(account, row, detail_level, source_account))


def group_allocation_rows(rows, account_resolver, detail_level="Salary Component"):
    grouped = defaultdict(lambda: {"amount": 0.0, "source_rows": [], "dimensions": {}, "account": None})
    for row in rows:
        if not row.get("included_in_gl", 1): continue
        resolved_account = account_resolver(row)
        account = row.get("target_account") or resolved_account
        role = row.get("posting_role") or posting_role(row)
        if hasattr(row, "posting_role"): row.posting_role = role
        key = gl_group_key(account, row, detail_level, resolved_account)
        bucket = grouped[key]
        bucket.update({
            "key": key, "account": account, "source_account": resolved_account, "dimensions": row_dimensions(row),
            "party_type": row.get("party_type"), "party": row.get("party"),
            "posting_role": role, "salary_component": row.get("salary_component"),
            "employee": row.get("employee"), "salary_slip": row.get("salary_slip"),
        })
        bucket["amount"] += flt(row.get("company_currency_amount") or row.get("allocated_amount"))
        bucket["source_rows"].append(row)
        if hasattr(row, "gl_group_key"): row.gl_group_key = key
    return list(grouped.values())


def estimated_expense_rows(rows, account_resolver, detail_level="Salary Component"):
    return len(group_allocation_rows(rows, account_resolver, detail_level))
