"""Paged, permission-aware APIs for the Frappe UI islands."""
from __future__ import annotations

from collections import Counter

import frappe
from frappe import _
from frappe.utils import cint

from qorg.qorg.document_cycles.api import get_project_document_cycles
from qorg.qorg.experience.journeys import get_project_journey
from qorg.qorg.project_management.complete_api import (
    get_employee_complete_workspace,
    get_project_finance_workspace,
)
from qorg.qorg.project_management.employee_insights import _require as require_employee
from qorg.qorg.project_management.insights_api import _require_project_read

PAGE_SIZES = {10, 20, 50, 100, 500}
MAX_PAGE_SIZE = 500


def _page_args(start=0, page_length=20):
    start = max(cint(start), 0)
    page_length = cint(page_length) or 20
    if page_length not in PAGE_SIZES:
        page_length = min(max(page_length, 1), MAX_PAGE_SIZE)
    return start, page_length


def _text_match(row, query):
    if not query:
        return True
    token = str(query).strip().lower()[:200]
    return any(token in str(value or "").lower() for value in row.values())


def _page(rows, start=0, page_length=20, total_capped=False):
    start, page_length = _page_args(start, page_length)
    total = len(rows)
    visible = rows[start : start + page_length]
    return {
        "rows": visible,
        "row_count": len(visible),
        "total_count": total,
        "total_capped": bool(total_capped),
        "has_next_page": start + len(visible) < total,
        "start": start,
        "page_length": page_length,
    }


@frappe.whitelist()
def get_project_finance_summary(project):
    _require_project_read(project)
    data = get_project_finance_workspace(project)
    return {
        "currency_groups": data.get("currency_groups") or [],
        "charts": data.get("charts") or {},
        "funding_agreements": data.get("funding_agreements") or [],
        "funding_sources": data.get("funding_sources") or [],
    }


@frappe.whitelist()
def get_project_finance_rows(project, section, start=0, page_length=20, search=None, currency=None, status=None):
    _require_project_read(project)
    mapping = {
        "budget_lines": ("budget_lines", "Budget Line"),
        "budget_periods": ("periods", "Budget Period"),
        "commitments": ("commitments", "Commitment Ledger"),
        "actuals": ("actuals", "GL Entry"),
        "funding_sources": ("funding_sources", "Funding Agreement"),
    }
    if section not in mapping:
        frappe.throw(_("Unsupported finance section: {0}").format(section))
    data = get_project_finance_workspace(project)
    key, doctype = mapping[section]
    rows = [dict(row) for row in (data.get(key) or [])]
    if currency:
        rows = [row for row in rows if currency in {row.get("currency"), row.get("base_currency"), row.get("agreement_currency"), row.get("donor_currency")}]
    if status:
        rows = [row for row in rows if status in {row.get("status"), row.get("lifecycle_status"), row.get("funding_status")}]
    rows = [row for row in rows if _text_match(row, search)]
    for index, row in enumerate(rows):
        if section == "budget_periods":
            row["name"] = row.get("budget_period") or row.get("name")
        elif section == "funding_sources":
            row["name"] = row.get("funding_agreement") or row.get("donor") or row.get("parent")
        row["doctype"] = doctype
        row["_row_key"] = row.get("name") or f"{section}-{start}-{index}"
    return _page(rows, start, page_length)


@frappe.whitelist()
def get_employee_workload_summary(employee):
    require_employee(employee)
    data = get_employee_complete_workspace(employee)
    return {
        "task_summary": data.get("task_summary") or {},
        "project_role_count": len(data.get("projects") or []),
        "section_counts": {
            "project_roles": len(data.get("projects") or []),
            "tasks": len(data.get("tasks") or []),
            "funding_allocations": len(data.get("funding_destinations") or []),
            "timesheets": len(data.get("timesheets") or []),
            "effort_certifications": len(data.get("effort") or []),
        },
        "effort_doctype": data.get("effort_doctype"),
    }


@frappe.whitelist()
def get_employee_workload_rows(employee, section, start=0, page_length=20, search=None, status=None):
    require_employee(employee)
    data = get_employee_complete_workspace(employee)
    mapping = {
        "project_roles": ("projects", "Project"),
        "tasks": ("tasks", "Task"),
        "funding_allocations": ("funding_destinations", None),
        "timesheets": ("timesheets", "Timesheet"),
        "effort_certifications": ("effort", data.get("effort_doctype")),
    }
    if section not in mapping:
        frappe.throw(_("Unsupported workload section: {0}").format(section))
    key, doctype = mapping[section]
    rows = [dict(row) for row in (data.get(key) or [])]
    if status:
        rows = [row for row in rows if row.get("status") == status]
    rows = [row for row in rows if _text_match(row, search)]
    for index, row in enumerate(rows):
        if section == "project_roles":
            row["name"] = row.get("project")
        elif section == "funding_allocations":
            row["name"] = row.get("project") or row.get("funding_agreement") or row.get("budget_line")
            row["doctype"] = "Project" if row.get("project") else None
        elif doctype:
            row["doctype"] = doctype
        row["_row_key"] = row.get("name") or f"{section}-{start}-{index}"
    return _page(rows, start, page_length)


@frappe.whitelist()
def get_project_cycle_page(project, cycle="Procurement", start=0, page_length=20, search=None, status=None, stage=None):
    from qorg.qorg.experience.journeys import JOURNEY_REGISTRY
    if cycle not in JOURNEY_REGISTRY:
        frappe.throw(_("Unsupported document cycle."))
    graph = get_project_journey(project, cycle)
    nodes = [dict(row) for row in (graph.get("nodes") or [])]
    if status:
        nodes = [row for row in nodes if row.get("normalized_status") == status or row.get("status") == status]
    if stage:
        nodes = [row for row in nodes if row.get("stage") == stage]
    nodes = [row for row in nodes if _text_match(row, search)]
    for index, row in enumerate(nodes):
        row["_row_key"] = row.get("name") or f"{cycle}-{start}-{index}"
    payload = _page(nodes, start, page_length)
    payload.update({
        "cycle": cycle,
        "summary": graph.get("summary") or {},
        "edges": graph.get("edges") or [],
        "findings": graph.get("findings") or [],
        "stages": graph.get("stages") or [],
        "stage_summary": graph.get("stage_summary") or [],
        "mode": graph.get("mode") or "Standard Only",
        "statuses": sorted({row.get("normalized_status") for row in (graph.get("nodes") or []) if row.get("normalized_status")}),
    })
    return payload
