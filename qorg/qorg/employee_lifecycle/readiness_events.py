"""Refresh derived employee readiness after native source transactions."""
from __future__ import annotations

import frappe


def source_changed(doc, method=None):
    """Collect both old and current relationships; never save native documents."""
    if frappe.flags.in_migrate or frappe.flags.in_install:
        return
    before = doc.get_doc_before_save()
    companies = set()
    for record in (doc, before):
        if not record:
            continue
        if record.doctype == "Employee":
            queue_employee(record.name)
        elif record.doctype in ("Project", "Task"):
            project = record.name if record.doctype == "Project" else record.get("project")
            if project:
                for onboarding in frappe.get_all("Employee Onboarding", filters={"project": project, "docstatus": 1},
                                                  fields=["employee", "job_offer", "company"]):
                    queue_employee(_onboarding_employee(onboarding))
        elif record.doctype == "Employee Onboarding":
            queue_employee(_onboarding_employee(record))
        elif record.doctype == "Contract":
            if record.get("qorg_contract_type") == "Employment Contract":
                queue_employee(record.get("qorg_employee"))
        elif record.doctype == "Employee Document Record":
            if record.get("subject_doctype") == "Employee":
                queue_employee(record.get("subject_name"))
        elif record.doctype == "Holiday List Assignment":
            if record.get("applicable_for") == "Employee":
                queue_employee(record.get("assigned_to"))
            elif record.get("applicable_for") == "Company" and record.get("assigned_to"):
                # A company assignment may apply to thousands of employees.
                # Recalculate in a long job after the source transaction commits.
                companies.add(record.assigned_to)
        else:
            queue_employee(record.get("employee"))
    for company in sorted(companies):
        frappe.enqueue(refresh_company, queue="long", enqueue_after_commit=True, company=company)


def _onboarding_employee(onboarding):
    if onboarding.get("employee"):
        return onboarding.employee
    if onboarding.get("job_offer") and frappe.get_meta("Employee").has_field("job_offer"):
        filters = {"job_offer": onboarding.job_offer}
        if onboarding.get("company"):
            filters["company"] = onboarding.company
        return frappe.db.get_value("Employee", filters, "name")


def queue_employee(employee):
    if not employee or frappe.flags.in_migrate or frappe.flags.in_install:
        return
    if not frappe.get_meta("Employee").has_field("qorg_service_readiness_json"):
        return
    key = "qorg_pending_employee_readiness"
    pending = getattr(frappe.local, key, None)
    if pending is None:
        pending = set()
        setattr(frappe.local, key, pending)

        def flush():
            setattr(frappe.local, key, None)
            for name in sorted(pending):
                refresh_employee(name)

        frappe.db.before_commit.add(flush)
        frappe.db.after_rollback.add(lambda: setattr(frappe.local, key, None))
    pending.add(employee)


def refresh_employee(employee):
    from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled
    from qorg.qorg.employee_lifecycle.documents import evaluate_readiness_with_documents
    company = frappe.db.get_value("Employee", employee, "company")
    if company and company_gate_enabled(company, "enable_extended_employee_lifecycle"):
        evaluate_readiness_with_documents(employee, persist=True)


def refresh_company(company):
    from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled
    if not company_gate_enabled(company, "enable_extended_employee_lifecycle"):
        return
    for employee in frappe.get_all("Employee", filters={"company": company, "status": "Active"}, pluck="name"):
        refresh_employee(employee)
