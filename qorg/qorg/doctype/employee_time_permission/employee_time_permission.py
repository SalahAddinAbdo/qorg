import frappe
from frappe import _
from frappe.model.document import Document
from frappe.utils import get_datetime, getdate, time_diff_in_seconds
from qorg.qorg.employee_mobility.services import apply_policy, reverse_usage, set_shift_snapshot
from qorg.qorg.employee_mobility.routing import set_initial_responsibility
from qorg.qorg.employee_mobility.time_scope import non_rejected_draft_condition
from qorg.qorg.employee_mobility.time_state import managed_state_values


class EmployeeTimePermission(Document):
    def validate(self):
        self.permitted_from, self.permitted_to = get_datetime(self.permitted_from), get_datetime(self.permitted_to)
        if self.permitted_to <= self.permitted_from:
            frappe.throw(_("Permitted To must be after Permitted From."))
        if getdate(self.permission_date) != self.permitted_from.date():
            frappe.throw(_("Permission Date must match Permitted From."))
        self.requested_minutes = int(time_diff_in_seconds(self.permitted_to, self.permitted_from) // 60)
        if self.requested_minutes<1:frappe.throw(_("Permission must be at least one minute."))
        if not frappe.db.exists("Employee",{"name":self.employee,"company":self.company,"status":"Active"}):frappe.throw(_("Active employee must belong to the permission company."))
        self._validate_type_rules()
        if self.is_new(): set_initial_responsibility(self)
        frappe.db.get_value("Employee",self.employee,"name",for_update=True)
        self._validate_overlap()
        set_shift_snapshot(self)
        apply_policy(self)
        self._validate_shift_window()
        if self.docstatus==0:
            self._reset_processing()
            self.permission_status = "Draft"

    def before_submit(self):
        self._reset_processing()
        self.permission_status = "Reconciliation Pending"

    def _reset_processing(self):
        self.reconciliation_status="Pending";self.processing_status="Pending"
        for field in ("ledger_entry","attendance_request","leave_application","payroll_reference","payroll_doctype","reconciled_on","reconciled_by","processed_on","processed_by","actual_start","actual_end","first_in","final_out","exit_out","return_in","checkin_summary","pairing_method","processing_notes"):
            self.set(field,None)
        for field in ("actual_minutes","chargeable_minutes","excess_minutes"):self.set(field,0)

    def on_submit(self):
        # Usage is intentionally posted only after attendance reconciliation.
        if self.workflow_state in (None, "", "Approved"):
            values = managed_state_values("Reconciliation Pending")
            if values:
                self.db_set(values, update_modified=False)

    def before_cancel(self):
        targets=(("Attendance Request",self.attendance_request),("Leave Application",self.leave_application),
                 (self.payroll_doctype,self.payroll_reference))
        for doctype,name in targets:
            if doctype and name and frappe.db.exists(doctype,{"name":name,"docstatus":["<",2]}):
                frappe.throw(_("Cancel or remove linked {0} {1} before cancelling this permission.").format(doctype,name))

    def on_cancel(self):
        reverse_usage(self)
        self.db_set("permission_status", "Cancelled", update_modified=False)

    def _validate_type_rules(self):
        rules = frappe.db.get_value("Time Permission Type", self.permission_type,
            ["active", "requires_reason", "requires_attachment", "requires_destination", "requires_project",
             "allow_late_arrival", "allow_early_departure", "allow_temporary_exit", "allow_full_shift"], as_dict=True)
        if not rules or not rules.active:
            frappe.throw(_("Select an active Permission Type."))
        required = ((rules.requires_reason, self.reason, _("Reason")), (rules.requires_attachment, self.attachment, _("Supporting Attachment")),
                    (rules.requires_destination, self.destination, _("Destination")), (rules.requires_project, self.project, _("Project")))
        missing = [label for required_flag, value, label in required if required_flag and not value]
        if missing:
            frappe.throw(_("Required fields: {0}.").format(", ".join(missing)))
        allowed = {"Late Arrival": rules.allow_late_arrival, "Early Departure": rules.allow_early_departure,
                   "Temporary Exit": rules.allow_temporary_exit, "Full Shift": rules.allow_full_shift, "Other": 1}
        if not allowed.get(self.timing):
            frappe.throw(_("Timing {0} is not allowed for this Permission Type.").format(self.timing))

    def _validate_shift_window(self):
        if self.timing == "Full Shift" and (self.permitted_from != self.shift_start or self.permitted_to != self.shift_end):
            frappe.throw(_("Full Shift permission must match the entire applicable shift."))
        if self.timing=="Late Arrival" and self.permitted_from!=self.shift_start:frappe.throw(_("Late Arrival must begin at shift start."))
        if self.timing=="Early Departure" and self.permitted_to!=self.shift_end:frappe.throw(_("Early Departure must end at shift end."))
        if self.permitted_from < self.shift_start or self.permitted_to > self.shift_end:
            frappe.throw(_("Permission time must remain inside the applicable shift window."))

    def _validate_overlap(self):
        rows = frappe.db.sql(f"""select name from `tabEmployee Time Permission`
            where name!=%s and employee=%s and docstatus<2 and {non_rejected_draft_condition()} and permitted_from<%s and permitted_to>%s limit 1""",
            (self.name or "", self.employee, self.permitted_to, self.permitted_from), pluck=True)
        if rows:
            frappe.throw(_("Permission overlaps {0}.").format(frappe.bold(rows[0])))
