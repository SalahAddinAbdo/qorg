"""Read-only deployment checks for the cumulative QOrg 143 release candidate.

Bench console/execute only (intentionally not whitelisted). No documents are
created, changed, submitted, cancelled or deleted. Test on a cloned site
before any production deployment. Results are observations, not UAT approval.
"""
from __future__ import annotations

import frappe


STANDARD_FIELDS = {
    "Company": ("default_currency",),
    "Project": ("company", "project_name"),
    "Material Request": ("company", "material_request_type", "items"),
    "Purchase Order": ("company", "supplier", "items"),
    "Purchase Receipt": ("company", "supplier", "items"),
    "Purchase Invoice": ("company", "supplier", "items"),
    "Stock Entry": ("company", "purpose", "items"),
    "Stock Ledger Entry": ("company", "warehouse", "posting_date"),
    "Asset": ("company", "asset_name"),
    "Asset Movement": ("company", "transaction_date"),
    "GL Entry": ("company", "account", "voucher_no", "is_cancelled"),
    "Journal Entry": ("company", "accounts"),
    "Payment Entry": ("company", "references"),
    "Employee": ("company", "user_id"),
    "Employee Checkin": ("employee", "time", "qorg_client_request_id"),
    "Shift Assignment": ("employee", "shift_type", "start_date", "end_date"),
    "Payroll Entry": ("company", "start_date", "end_date"),
    "Salary Slip": ("company", "employee", "payroll_entry"),
    "Travel Request": ("company", "employee"),
    "Employee Advance": ("company", "employee", "qorg_travel_request"),
    "Expense Claim": ("company", "employee", "qorg_travel_request"),
}
QORG_FIELDS = {
    "Company Feature Settings": ("company",),
    "Budget Line": ("project", "budget_line", "recognition_basis"),
    "Budget Period": ("company", "from_date", "to_date"),
    "Commitment Ledger": ("company", "entries"),
    "Cost Distribution Ledger": ("company", "source_doctype", "source_document"),
    "Service Allowance Accrual": ("company", "lines", "cost_distributions", "currency"),
    "Service Allowance Line": ("project", "net_payable", "funding_agreement", "include"),
    "Cost Distribution Row": ("source_row", "source_child_doctype", "allocated_amount"),
    "Shared Cost Allocation Run": ("company", "posting_date"),
    "Payroll Allocation Run": ("company", "payroll_entry"),
    "Employee Time Permission": ("company", "employee"),
    "Travel Report": ("company", "travel_request"),
    "Vehicle Trip": ("company", "vehicle", "driver"),
    "Trip Feedback": ("vehicle_trip", "reviewer", "confidential"),
    "Funding Agreement": ("company", "project", "agreement_currency"),
    "Project Closure": ("project",),
}
ACCRUAL_REPORTS = (
    "Service and Allowance Accrual Register", "Site Rent Register",
    "Daily Worker Entitlement Register", "Volunteer Allowance Register",
)


def _assert_operator():
    if frappe.session.user != "Administrator" and "System Manager" not in frappe.get_roles():
        frappe.throw("Release checks require an administrator.", frappe.PermissionError)


def inspect_site():
    """Metadata, app dependency and active accrual migration coverage check."""
    _assert_operator()
    apps = set(frappe.get_installed_apps())
    result = {"mode": "read-only", "installed_apps": sorted(apps),
              "missing_apps": sorted({"frappe", "erpnext", "hrms", "qorg"} - apps),
              "missing_doctypes": [], "missing_fields": [], "report_reference_issues": [],
              "accrual_migration_issues": [], "report_role_notes": []}
    for dt, fields in {**STANDARD_FIELDS, **QORG_FIELDS}.items():
        if not frappe.db.exists("DocType", dt):
            result["missing_doctypes"].append(dt)
            continue
        meta = frappe.get_meta(dt)
        for field in fields:
            if not meta.has_field(field):
                result["missing_fields"].append({"doctype": dt, "field": field})
    for name in ACCRUAL_REPORTS:
        if not frappe.db.exists("Report", name):
            result["report_reference_issues"].append({"report": name, "issue": "Missing report"})
        elif frappe.db.get_value("Report", name, "ref_doctype") != "Service Allowance Accrual":
            result["report_reference_issues"].append({"report": name, "issue": "Legacy or unexpected reference"})
    from qorg.qorg.cost_distribution.service_allowance_migration import (
        _coverage_errors, inspect_legacy_schema, OLD_MAIN, OLD_LINE, NEW_MAIN, NEW_LINE,
    )
    if all(frappe.db.exists("DocType", dt) for dt in (OLD_MAIN, OLD_LINE, NEW_MAIN, NEW_LINE)):
        result["accrual_migration_issues"] = _coverage_errors()
    else:
        result["accrual_migration_issues"] = inspect_legacy_schema()
    # A Report Role need not itself confer document read: a user may have
    # multiple roles or explicit sharing. These are review notes, not grants.
    from pathlib import Path
    app_path = Path(frappe.get_app_path("qorg"))
    import json
    for path in sorted(app_path.glob("**/report/*/*.json")):
        definition = json.loads(path.read_text(encoding="utf-8"))
        name = definition.get("name")
        if not name or not frappe.db.exists("Report", name):
            continue
        report = frappe.get_doc("Report", name)
        ref = report.get("ref_doctype")
        if not ref or not frappe.db.exists("DocType", ref):
            continue
        read_roles = {p.role for p in frappe.get_meta(ref).permissions if p.get("read")}
        report_roles = {r.role for r in report.get("roles") or []}
        unmatched = sorted(report_roles - read_roles)
        if unmatched:
            result["report_role_notes"].append({"report": name, "reference": ref, "roles_without_direct_read": unmatched})
    keys = ("missing_apps", "missing_doctypes", "missing_fields", "report_reference_issues", "accrual_migration_issues")
    result["metadata_checks_passed"] = not any(result[key] for key in keys)
    result["runtime_uat_passed"] = False
    return result


def probe_company_scope(user, permitted_company, forbidden_company):
    """Run with an existing non-admin test user restricted to one company.

    Does not create user permissions and never outputs document contents.
    Returns the expected include/exclude observations for the supplied user.
    """
    _assert_operator()
    if user in ("Administrator", "Guest") or not user or permitted_company == forbidden_company:
        frappe.throw("Use a real non-admin test user and two distinct companies.")
    if not frappe.db.exists("User", user) or not frappe.db.exists("Company", permitted_company) or not frappe.db.exists("Company", forbidden_company):
        frappe.throw("The supplied test user and Companies must exist.")
    original = frappe.session.user
    result = {"mode": "read-only", "allowed_company_visible": False,
              "forbidden_company_blocked": False, "sources": [], "runtime_uat_passed": False}
    try:
        frappe.set_user(user)
        from qorg.qorg.enterprise_foundation.report_security import visible_companies, readable_names
        companies = visible_companies()
        result["allowed_company_visible"] = permitted_company in companies
        try:
            visible_companies([forbidden_company])
        except frappe.PermissionError:
            result["forbidden_company_blocked"] = True
        for dt in ("Project", "Service Allowance Accrual", "Commitment Ledger", "Cost Distribution Ledger",
                   "Stock Entry", "Vehicle Trip", "Travel Report", "Payroll Allocation Run"):
            if not frappe.db.exists("DocType", dt):
                result["sources"].append({"doctype": dt, "result": "not installed"})
                continue
            try:
                names = readable_names(dt, {"company": forbidden_company})
                result["sources"].append({"doctype":dt, "forbidden_rows":len(names),
                                          "result":"review" if names else "no forbidden rows"})
            except frappe.PermissionError:
                result["sources"].append({"doctype":dt,"result":"read denied"})
    finally:
        frappe.set_user(original)
    return result
