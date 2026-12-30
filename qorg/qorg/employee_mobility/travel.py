from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import date_diff, flt, get_datetime
from qorg.qorg.employee_mobility.cost_engine import calculate_row, validate_funding
from qorg.qorg.employee_mobility.routing import set_initial_responsibility
from qorg.qorg.employee_mobility.link_filters import validate_employee, validate_project, validate_task, validate_budget_line, validate_funding_agreement


from qorg.qorg.employee_mobility.settings import require_travel_enabled
from qorg.qorg.project_management.grant_settings import validate_controlled_budget_line

class TravelRequestMixin:
    def validate(self):
        require_travel_enabled(self.company)
        validate_employee(self.employee,self.company,self.qorg_branch)
        if self.is_new():
            from qorg.qorg.workflow.provisioning import has_active_workflow
            if has_active_workflow(self.doctype):
                set_initial_responsibility(self)
        previous = self.get_doc_before_save()
        if self.docstatus == 0 or (previous and previous.docstatus == 0):
            for field in ("qorg_departed","qorg_returned"):
                self.set(field,0)
            for field in ("qorg_actual_departure","qorg_actual_return","qorg_closed_on","qorg_reopened_on","qorg_reopen_reason","qorg_travel_report","qorg_vehicle_request","qorg_missing_report_reminder_on"):
                self.set(field,None)
        # Derive authoritative itinerary dates before date-dependent checks.
        self._qorg_validate_itinerary()
        validate_project(self.qorg_project,self.company)
        validate_task(self.qorg_task,self.qorg_project,self.qorg_departure)
        validate_budget_line(self.qorg_budget_line,self.qorg_project)
        validate_controlled_budget_line(self.qorg_budget_line,self.company,self.qorg_project,"Travel")
        validate_funding_agreement(self.qorg_funding_agreement,self.qorg_project,self.qorg_departure)
        if self.docstatus == 0 or (previous and previous.docstatus == 0):
            self._qorg_validate_new_funding_links()
        super().validate()
        self._qorg_validate_tasks()
        self._qorg_calculate_costs()
        self._qorg_validate_funding()
        self._qorg_validate_advance()
        self._qorg_validate_workflow_requirements()

    def _qorg_validate_new_funding_links(self):
        from qorg.qorg.project_management.grant_settings import (
            grant_settings, validate_funding_agreement as validate_agreement,
            validate_budget_line as validate_line,
        )
        if not grant_settings(self.company).enabled:
            return
        # Explicit funding allocations can refer to a different project than
        # the header. Validate each allocation against its own project.
        links = [(self.qorg_project, self.qorg_budget_line, self.qorg_funding_agreement)]
        links.extend((row.project or self.qorg_project, row.budget_line, row.funding_agreement)
                     for row in self.qorg_funding or [])
        for project, budget_line, agreement in links:
            if not agreement:
                continue
            validate_agreement(agreement, self.company, project, self.qorg_departure,
                               new_commitment=True, enforce_eligibility=True)
            validate_agreement(agreement, self.company, project, self.qorg_return,
                               new_commitment=True, enforce_eligibility=True)
            if budget_line:
                validate_line(budget_line, self.company, project, agreement)

    def _qorg_validate_itinerary(self):
        rows = list(self.itinerary or [])
        if not rows:
            frappe.throw(_("Add at least one Travel Itinerary row."))
        if any(not row.departure_date or not row.arrival_date for row in rows):
            frappe.throw(_("Each itinerary row requires departure and arrival."))
        rows.sort(key=lambda row: get_datetime(row.departure_date))
        previous_arrival = None
        for row in rows:
            if not row.travel_from or not row.travel_to or not row.departure_date or not row.arrival_date:
                frappe.throw(_("Each itinerary row requires origin, destination, departure, and arrival."))
            departure, arrival = get_datetime(row.departure_date), get_datetime(row.arrival_date)
            if arrival <= departure:
                frappe.throw(_("Travel arrival must be after departure in row {0}.").format(row.idx))
            if previous_arrival and departure < previous_arrival:
                frappe.throw(_("Travel itinerary rows overlap at row {0}.").format(row.idx))
            previous_arrival = arrival
        first, last = rows[0], rows[-1]
        self.qorg_departure, self.qorg_return = first.departure_date, last.arrival_date
        self.qorg_origin, self.qorg_destination = first.travel_from, last.travel_to
        self.qorg_duration_days = max(1, date_diff(get_datetime(last.arrival_date).date(), get_datetime(first.departure_date).date()) + 1)

    def _qorg_validate_tasks(self):
        for row in self.qorg_assignments or []:
            if row.start_time and row.end_time:
                start = get_datetime(f"{row.task_date} {row.start_time}")
                end = get_datetime(f"{row.task_date} {row.end_time}")
                if end <= start:
                    frappe.throw(_("Task end must be after start in row {0}.").format(row.idx))
                row.hours = flt((end - start).total_seconds() / 3600, 2)
            if row.task and row.project:
                linked_project = frappe.db.get_value("Task", row.task, "project")
                if linked_project and linked_project != row.project:
                    frappe.throw(_("Task project mismatch in row {0}.").format(row.idx))

    def _qorg_calculate_costs(self):
        calculated = requested = approved = 0.0
        for row in self.costings or []:
            calculate_row(row)
            calculated += flt(row.qorg_base_calculated)
            requested += flt(row.qorg_base_requested)
            approved += flt(row.qorg_base_approved)
        self.qorg_estimated_total = flt(calculated, 2)
        self.qorg_requested_total = flt(requested, 2)
        self.qorg_approved_total = flt(approved, 2)

    def _qorg_validate_funding(self):
        balanced = bool(frappe.db.get_single_value("Travel Settings", "require_funding_balance"))
        totals = validate_funding(self.costings or [], self.qorg_funding or [], balanced)
        self.qorg_funded_total = totals["funded_total"]
        self.qorg_funding_gap = totals["funding_gap"]
        self.qorg_direct_paid = totals["direct_paid"]
        self.qorg_employee_advance = totals["employee_advance"]

    def _qorg_validate_advance(self):
        self.qorg_advance_eligible = flt(self.qorg_employee_advance)
        if not any(row.travel_advance_required for row in self.itinerary or []):
            return
        requested = sum(flt(row.advance_amount) for row in self.itinerary or [] if row.travel_advance_required)
        configured=frappe.db.get_single_value("Travel Settings", "max_advance_percent")
        percent = 100 if configured is None else flt(configured)
        maximum = flt(self.qorg_advance_eligible) * percent / 100
        if requested > maximum + 0.01:
            frappe.throw(_("Requested travel advance {0} exceeds funded advance eligibility {1}.").format(requested, maximum))

    def _qorg_validate_workflow_requirements(self):
        settings = frappe.get_single("Travel Settings")
        if self.qorg_security_required and settings.require_security_review and not self.qorg_logistics_notes:
            frappe.throw(_("Logistics Notes are required when Security Review is required."))
        if self.qorg_vehicle_required and settings.require_vehicle_request and self.docstatus == 1 and self.qorg_departed and not self.qorg_vehicle_request:
            frappe.throw(_("Create the required Vehicle Request before departure."))
