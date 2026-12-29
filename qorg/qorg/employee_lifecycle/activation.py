from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

import frappe
from frappe import _
from frappe.utils import getdate, now_datetime, today


@dataclass
class ServiceCheck:
    service: str
    ready: bool
    effective_date: str | None = None
    blockers: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    evidence: dict = field(default_factory=dict)


@dataclass
class ReadinessResult:
    employee: str
    evaluated_on: str
    services: dict[str, ServiceCheck]

    @property
    def overall_status(self):
        ready = [row.ready for row in self.services.values()]
        if all(ready):
            return "Ready"
        if any(ready):
            return "Partially Ready"
        return "Blocked"

    def as_dict(self):
        return {
            "employee": self.employee,
            "evaluated_on": self.evaluated_on,
            "overall_status": self.overall_status,
            "services": {name: asdict(row) for name, row in self.services.items()},
        }


def evaluate_employee_readiness(employee_name, persist=True, effective_dates=None):
    employee = frappe.get_doc("Employee", employee_name)
    contract = _employment_contract(employee)
    template = _contract_template(contract)
    effective_dates = effective_dates or {}
    employment = _employment_check(employee, contract, template, effective_dates)
    payroll = _payroll_check(employee, contract, template, employment, effective_dates)
    attendance = _attendance_check(employee, contract, template, employment, effective_dates)
    leave = _leave_check(employee, contract, template, employment, effective_dates)
    result = ReadinessResult(employee.name, str(now_datetime()), {
        "employment": employment,
        "payroll": payroll,
        "attendance": attendance,
        "leave": leave,
    })
    if persist:
        _persist_readiness(employee, result)
    return result


def activate_ready_services(employee_name, services=None, effective_dates=None):
    employee = frappe.get_doc("Employee", employee_name)
    employee.check_permission("write")
    from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled
    if not company_gate_enabled(employee, "enable_extended_employee_lifecycle"):
        frappe.throw(_("Extended employee lifecycle is disabled for this company."))
    from qorg.qorg.employee_lifecycle.documents import evaluate_readiness_with_documents

    field_map = {
        "employment": "qorg_employment_effective_date",
        "payroll": "qorg_payroll_effective_date",
        "attendance": "qorg_attendance_effective_date",
        "leave": "qorg_leave_effective_date",
    }
    if services is not None and (not isinstance(services, (list, tuple)) or not services):
        frappe.throw(_("Services must be a non-empty list."))
    if services and any(not isinstance(service,str) for service in services):
        frappe.throw(_("Unknown activation service."))
    requested = list(dict.fromkeys(services)) if services else list(field_map)
    if any(service not in field_map for service in requested):
        frappe.throw(_("Unknown activation service."))
    if effective_dates is not None and not isinstance(effective_dates, dict):
        frappe.throw(_("Effective dates must be a mapping."))
    effective_dates = effective_dates or {}
    if set(effective_dates) - set(requested):
        frappe.throw(_("Effective dates must refer to requested services."))
    frappe.db.get_value("Employee", employee.name, "name", for_update=True)
    employee = frappe.get_doc("Employee", employee_name)
    employee.check_permission("write")
    contract = _employment_contract(employee)
    proposed_dates = {}
    for service in requested:
        fieldname = field_map[service]
        if not employee.meta.has_field(fieldname):
            frappe.throw(_("Service activation fields have not been provisioned."))
        proposed = effective_dates.get(service) or _date(employee, contract, service)
        _validate_activation_date(employee, contract, service, proposed)
        if employee.get(fieldname) and getdate(employee.get(fieldname)) != getdate(proposed):
            frappe.throw(_("An existing {0} effective date cannot be overwritten by activation.").format(service))
        proposed_dates[service] = str(getdate(proposed))
    result = evaluate_readiness_with_documents(employee_name, persist=False, effective_dates=proposed_dates)
    blockers = {service: result.services[service].blockers for service in requested if not result.services[service].ready}
    if blockers:
        frappe.throw(_("Services are blocked: {0}").format(json.dumps(blockers, ensure_ascii=False)))
    if not employee.meta.has_field("qorg_activated_services_json"):
        frappe.throw(_("Service activation fields have not been provisioned."))
    values = {}
    previously = _activated_services(employee)
    activated = [service for service in requested if service not in previously]
    for service in requested:
        fieldname = field_map[service]
        if not employee.get(fieldname):
            values[fieldname] = proposed_dates[service]
    if activated:
        values["qorg_activated_services_json"] = json.dumps(sorted(previously | set(activated)))
    if values:
        for fieldname, value in {"qorg_service_activated_on": now_datetime(), "qorg_service_activated_by": frappe.session.user}.items():
            if employee.meta.has_field(fieldname):
                values[fieldname] = value
        frappe.db.set_value("Employee", employee.name, values, update_modified=True)
    evaluate_readiness_with_documents(employee_name, persist=True)
    return {"employee": employee.name, "activated": activated, "effective_dates": proposed_dates}


def _employment_check(employee, contract, template, effective_dates=None):
    blockers, warnings, evidence = [], [], {}
    if employee.status != "Active":
        blockers.append(_("Employee must be Active."))
    if not employee.date_of_joining:
        blockers.append(_("Date of Joining is required."))
    if not contract:
        blockers.append(_("An Employment Contract is required."))
    else:
        evidence["contract"] = contract.name
        if contract.get("qorg_employee") != employee.name or contract.get("qorg_contract_type") != "Employment Contract":
            blockers.append(_("Employment Contract must belong to this employee."))
        if contract.get("qorg_company") and contract.get("qorg_company") != employee.company:
            blockers.append(_("Employment Contract must belong to the employee company."))
        if contract.docstatus == 2 or contract.get("qorg_lifecycle_status") in {"Cancelled", "Terminated", "Expired", "Superseded"}:
            blockers.append(_("Employment Contract is not current."))
        if contract.get("qorg_lifecycle_status") not in {"Active", "Approved", "Expiring"}:
            blockers.append(_("Employment Contract must be Approved, Active or Expiring."))
        if template and template.get("qorg_changes_require_legal_review") and contract.get("qorg_terms_modified_after_copy"):
            blockers.append(_("Modified contract terms require legal review."))
        if contract.meta.has_field("is_signed") and not contract.get("is_signed"):
            blockers.append(_("Employment Contract must be signed."))
        if template and template.get("qorg_work_commencement_required"):
            notice = contract.get("qorg_work_commencement_notice")
            row = frappe.db.get_value("Work Commencement Notice", notice, ["employee", "status", "docstatus", "actual_commencement_date"], as_dict=True) if notice else None
            if not row or row.employee != employee.name or row.docstatus != 1 or row.status != "Commenced":
                blockers.append(_("A submitted Work Commencement Notice for this employee is required."))
            elif row.actual_commencement_date and getdate(_date(employee, contract, "employment", effective_dates)) < getdate(row.actual_commencement_date):
                blockers.append(_("Employment activation cannot precede actual commencement."))
        if template and template.get("qorg_onboarding_required"):
            onboarding = _onboarding(employee.name)
            if not onboarding:
                blockers.append(_("Employee Onboarding is required."))
            else:
                evidence["onboarding"] = onboarding.name
                completion = onboarding.get("qorg_completion_percent")
                if completion is not None and float(completion or 0) < 100:
                    blockers.append(_("Employee Onboarding must reach 100% completion."))
                if onboarding.docstatus != 1:
                    blockers.append(_("Employee Onboarding must be submitted."))
                if onboarding.get("boarding_status") and onboarding.get("boarding_status") != "Completed":
                    blockers.append(_("Complete the native onboarding activities before employment activation."))
    blockers.extend(_date_blockers(employee, contract, _date(employee, contract, "employment", effective_dates)))
    return ServiceCheck("employment", not blockers, _date(employee, contract, "employment", effective_dates), blockers, warnings, evidence)


def _payroll_check(employee, contract, template, employment, effective_dates=None):
    blockers = list(employment.blockers)
    evidence = dict(employment.evidence)
    if template and template.get("qorg_bank_details_required") and not _first_employee_value(employee, "bank_ac_no", "bank_account", "salary_bank_account"):
        blockers.append(_("Bank details are required for payroll."))
    assignment = _effective_assignment("Salary Structure Assignment", employee.name, _date(employee, contract, "payroll", effective_dates))
    if template is None or template.get("qorg_salary_assignment_required", 1):
        if not assignment:
            blockers.append(_("A submitted Salary Structure Assignment effective on or before payroll activation is required."))
        else:
            evidence["salary_structure_assignment"] = assignment
    cost_centers = _payroll_cost_centers(employee, assignment)
    if not cost_centers:
        blockers.append(_("Payroll Cost Center is required."))
    else:
        evidence["cost_center"] = cost_centers[0]
        evidence["cost_centers"] = cost_centers
    blockers.extend(_accounting_dimension_blockers(employee))
    blockers.extend(_date_blockers(employee, contract, _date(employee, contract, "payroll", effective_dates)))
    if getdate(_date(employee, contract, "payroll", effective_dates)) < getdate(employment.effective_date):
        blockers.append(_("Payroll activation cannot precede employment activation."))
    return ServiceCheck("payroll", not blockers, _date(employee, contract, "payroll", effective_dates), blockers, [], evidence)


def _attendance_check(employee, contract, template, employment, effective_dates=None):
    blockers = list(employment.blockers)
    evidence = dict(employment.evidence)
    holiday_required = True if template is None else bool(template.get("qorg_holiday_list_required", 1))
    if holiday_required:
        holiday_list = _holiday_list(employee, _date(employee, contract, "attendance", effective_dates))
        if not holiday_list:
            blockers.append(_("Holiday List is required for attendance."))
        else:
            evidence["holiday_list"] = holiday_list
    shift_required = bool(template and template.get("qorg_shift_assignment_required"))
    if shift_required:
        assignment = _effective_assignment("Shift Assignment", employee.name, _date(employee, contract, "attendance", effective_dates))
        if not assignment:
            blockers.append(_("A current Shift Assignment is required."))
        else:
            evidence["shift_assignment"] = assignment
    blockers.extend(_date_blockers(employee, contract, _date(employee, contract, "attendance", effective_dates)))
    if getdate(_date(employee, contract, "attendance", effective_dates)) < getdate(employment.effective_date):
        blockers.append(_("Attendance activation cannot precede employment activation."))
    return ServiceCheck("attendance", not blockers, _date(employee, contract, "attendance", effective_dates), blockers, [], evidence)


def _leave_check(employee, contract, template, employment, effective_dates=None):
    blockers = list(employment.blockers)
    evidence = dict(employment.evidence)
    leave_required = True if template is None else bool(template.get("qorg_leave_policy_required", 1))
    if leave_required:
        assignment = _effective_assignment("Leave Policy Assignment", employee.name, _date(employee, contract, "leave", effective_dates))
        if not assignment:
            blockers.append(_("A submitted Leave Policy Assignment effective on or before leave activation is required."))
        else:
            evidence["leave_policy_assignment"] = assignment
    blockers.extend(_date_blockers(employee, contract, _date(employee, contract, "leave", effective_dates)))
    if getdate(_date(employee, contract, "leave", effective_dates)) < getdate(employment.effective_date):
        blockers.append(_("Leave activation cannot precede employment activation."))
    return ServiceCheck("leave", not blockers, _date(employee, contract, "leave", effective_dates), blockers, [], evidence)


def _employment_contract(employee):
    if employee.get("qorg_employment_contract") and frappe.db.exists("Contract", employee.qorg_employment_contract):
        return frappe.get_doc("Contract", employee.qorg_employment_contract)
    name = frappe.db.get_value("Contract", {"qorg_employee": employee.name, "qorg_contract_type": "Employment Contract", "docstatus": ["<", 2]}, "name", order_by="start_date desc")
    return frappe.get_doc("Contract", name) if name else None


def _contract_template(contract):
    return frappe.get_doc("Contract Template", contract.contract_template) if contract and contract.contract_template and frappe.db.exists("Contract Template", contract.contract_template) else None


def _onboarding(employee_name):
    name = frappe.db.get_value("Employee Onboarding", {"employee": employee_name, "docstatus": ["<", 2]}, "name", order_by="modified desc")
    if not name and frappe.get_meta("Employee").has_field("job_offer"):
        offer = frappe.db.get_value("Employee", employee_name, "job_offer")
        if offer:
            name = frappe.db.get_value("Employee Onboarding", {"job_offer": offer, "docstatus": ["<", 2]}, "name")
    if not name:
        return None
    onboarding = frappe.get_doc("Employee Onboarding", name)
    if onboarding.get("employee") and onboarding.employee != employee_name:
        return None
    return onboarding


def _effective_assignment(doctype, employee_name, effective_date):
    if not frappe.db.exists("DocType", doctype):
        return None
    meta = frappe.get_meta(doctype)
    filters = {"employee": employee_name, "docstatus": 1}
    date_field = next((f for f in ("from_date", "effective_from", "start_date") if meta.has_field(f)), None)
    if date_field and effective_date:
        filters[date_field] = ["<=", effective_date]
    end_field = next((f for f in ("effective_to", "end_date", "to_date") if meta.has_field(f)), None)
    if doctype == "Shift Assignment" and meta.has_field("status"):
        filters["status"] = "Active"
    fields = ["name"] + ([end_field] if end_field else [])
    rows = frappe.get_all(doctype, filters=filters, fields=fields,
                          order_by=f"{date_field} desc" if date_field else "modified desc", limit_page_length=0)
    for row in rows:
        if not end_field or not row.get(end_field) or not effective_date or getdate(row.get(end_field)) >= getdate(effective_date):
            return row.name
    return None


def _payroll_cost_centers(employee, assignment):
    """HRMS v16 assigns one or more payroll cost centres on the salary assignment."""
    if assignment:
        doc = frappe.get_doc("Salary Structure Assignment", assignment)
        centers = [row.cost_center for row in doc.get("payroll_cost_centers") or [] if row.cost_center]
        if centers:
            return list(dict.fromkeys(centers))
    center = _first_employee_value(employee, "payroll_cost_center", "cost_center")
    if not center and employee.get("department") and frappe.get_meta("Department").has_field("payroll_cost_center"):
        center = frappe.db.get_value("Department", employee.department, "payroll_cost_center")
    return [center] if center else []


def _holiday_list(employee, effective_date):
    """Use the same dated Employee/Company assignment resolution as HRMS v16."""
    if frappe.db.exists("DocType", "Holiday List Assignment"):
        from hrms.utils.holiday_list import get_holiday_list_for_employee
        return get_holiday_list_for_employee(employee.name, raise_exception=False, as_on=effective_date)
    return _first_employee_value(employee, "holiday_list", "default_holiday_list")


def _date(employee, contract, service, effective_dates=None):
    if effective_dates and effective_dates.get(service):
        return str(effective_dates[service])
    fields = {
        "employment": "qorg_employment_effective_date",
        "payroll": "qorg_payroll_effective_date",
        "attendance": "qorg_attendance_effective_date",
        "leave": "qorg_leave_effective_date",
    }
    employee_value = employee.get(fields[service]) if employee.meta.has_field(fields[service]) else None
    contract_value = contract.get(fields[service]) if contract and contract.meta.has_field(fields[service]) else None
    return str(employee_value or contract_value or employee.date_of_joining or today())


def _first_employee_value(employee, *fields):
    for fieldname in fields:
        if employee.meta.has_field(fieldname) and employee.get(fieldname):
            return employee.get(fieldname)
    return None


def _accounting_dimension_blockers(employee):
    if not frappe.db.exists("DocType", "Accounting Dimension"):
        return []
    meta = frappe.get_meta("Accounting Dimension")
    fields = ["name"]
    for fieldname in ("fieldname", "disabled", "mandatory_for_pl", "mandatory_for_bs"):
        if meta.has_field(fieldname):
            fields.append(fieldname)
    blockers = []
    for row in frappe.get_all("Accounting Dimension", fields=fields):
        if row.get("disabled"):
            continue
        if not (row.get("mandatory_for_pl") or row.get("mandatory_for_bs")):
            continue
        fieldname = row.get("fieldname")
        if fieldname and employee.meta.has_field(fieldname) and not employee.get(fieldname):
            blockers.append(_("Accounting Dimension {0} is required.").format(row.name))
    return blockers


def _date_blockers(employee, contract, value):
    value = getdate(value)
    blockers = []
    if employee.date_of_joining and value < getdate(employee.date_of_joining):
        blockers.append(_("Activation cannot be before Date of Joining."))
    if employee.get("relieving_date") and value > getdate(employee.get("relieving_date")):
        blockers.append(_("Activation cannot be after Relieving Date."))
    if contract and contract.get("start_date") and value < getdate(contract.get("start_date")):
        blockers.append(_("Activation cannot be before Contract Start Date."))
    if contract and contract.get("end_date") and value > getdate(contract.get("end_date")):
        blockers.append(_("Activation cannot be after Contract End Date."))
    return blockers


def _validate_activation_date(employee, contract, service, value):
    blockers = _date_blockers(employee, contract, value)
    if blockers:
        frappe.throw("{0}: {1}".format(service.title(), " ".join(blockers)))


def _activated_services(employee):
    try:
        values = json.loads(employee.get("qorg_activated_services_json") or "[]")
        return set(values) if isinstance(values,list) and all(isinstance(v,str) for v in values) else set()
    except (ValueError, TypeError):
        return set()


def _persist_readiness(employee, result):
    data = result.as_dict()
    blockers = []
    for service, check in data["services"].items():
        blockers.extend([f"{service}: {item}" for item in check["blockers"]])
    values = {}
    activated_fields = ["qorg_employment_effective_date", "qorg_payroll_effective_date", "qorg_attendance_effective_date", "qorg_leave_effective_date"]
    all_activated = all(employee.meta.has_field(fieldname) and employee.get(fieldname) for fieldname in activated_fields) and set(result.services) <= _activated_services(employee) and all(check.ready for check in result.services.values())
    persisted_status = "Activated" if all_activated else data["overall_status"]
    mapping = {
        "qorg_service_activation_status": persisted_status,
        "qorg_service_readiness_json": json.dumps(data, ensure_ascii=False, default=str),
        "qorg_service_blockers": "\n".join(blockers),
        "qorg_service_last_evaluated_on": now_datetime(),
    }
    for fieldname, value in mapping.items():
        if employee.meta.has_field(fieldname):
            values[fieldname] = value
    if values:
        frappe.db.set_value("Employee", employee.name, values, update_modified=False)


def protect_activation_confirmation(doc, method=None):
    """Only the activation service may record explicit confirmation."""
    fieldname = "qorg_activated_services_json"
    if not doc.meta.has_field(fieldname):
        return
    before = doc.get_doc_before_save()
    if (doc.get(fieldname) or "") != ((before.get(fieldname) if before else None) or ""):
        frappe.throw(_("Use Activate Ready Services to confirm service activation."), frappe.PermissionError)
    for field in ("qorg_service_activated_on","qorg_service_activated_by"):
        if doc.meta.has_field(field) and str(doc.get(field) or "") != str((before.get(field) if before else None) or ""):
            frappe.throw(_("Service activation audit fields are managed by the activation service."), frappe.PermissionError)
    if before:
        for service in _activated_services(before):
            field = f"qorg_{service}_effective_date"
            current, previous = doc.get(field), before.get(field)
            if doc.meta.has_field(field) and ((getdate(current) if current else None) != (getdate(previous) if previous else None)):
                frappe.throw(_("The confirmed {0} effective date cannot be changed directly.").format(service), frappe.PermissionError)
