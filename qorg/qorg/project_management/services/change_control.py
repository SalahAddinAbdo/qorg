"""Apply only explicitly authorized changes to records of the same project."""
from __future__ import annotations

import frappe
from frappe import _
from frappe.utils import flt, getdate, nowdate
from qorg.qorg.project_management.settings import get_project_cycle_settings

ALLOWED_FIELDS = {
    "Project": {"expected_start_date", "expected_end_date"},
    "Project Result": {"result_statement", "weight"},
    "Project Indicator": {"life_of_project_target", "reporting_frequency"},
    "Indicator Target Plan": {"period_target", "cumulative_target", "period_start_date", "period_end_date"},
    "Project Workplan Activity": {"planned_start_date", "planned_end_date", "planned_quantity", "weight"},
    "Project Compliance Deliverable": {"submission_due_date", "responsible_employee"},
}
LEGACY_FIELDS = {"target_value": "period_target", "due_date": "submission_due_date"}


def _configured_fields(settings):
    return {
        (row.get("target_doctype"), LEGACY_FIELDS.get(row.get("field_name"), row.get("field_name")))
        for row in settings.get("project_change_allowed_fields", []) if row.get("enabled")
    }


def _target(change, row):
    doctype, name = row.get("reference_doctype"), row.get("reference_document")
    if not doctype or not name:
        frappe.throw(_("Choose a reference document for every affected item."))
    target = frappe.get_doc(doctype, name)
    target.check_permission("read")
    if doctype == "Project":
        linked_project = target.name
    else:
        linked_project = target.get("project")
    if linked_project != change.project:
        frappe.throw(_("Affected document {0} must belong to the same Project.").format(name))
    return target


def _typed_value(df, value):
    if value is None or value == "":
        return None
    if df.fieldtype in ("Float", "Percent", "Currency", "Int"):
        try:
            value = float(value)
        except (TypeError, ValueError):
            frappe.throw(_("Enter a valid numeric proposed value."))
        import math
        if not math.isfinite(value):
            frappe.throw(_("Enter a finite numeric proposed value."))
        if df.fieldtype == "Int":
            if not value.is_integer():
                frappe.throw(_("Enter a whole number."))
            return int(value)
        return value
    if df.fieldtype == "Date":
        return getdate(value)
    if df.fieldtype == "Select" and value not in (df.options or "").splitlines():
        frappe.throw(_("The proposed value is not a valid option."))
    return value


def _matches(df, left, right):
    if left in (None, "") or right in (None, ""):
        return left in (None, "") and right in (None, "")
    return _typed_value(df, left) == _typed_value(df, right)


def _field(target, row, settings):
    field = row.get("field_name")
    if not field:
        return None
    if field not in ALLOWED_FIELDS.get(target.doctype, set()) or (target.doctype, field) not in _configured_fields(settings):
        frappe.throw(_("Field {0}.{1} is not enabled for automated change application.").format(target.doctype, field))
    df = target.meta.get_field(field)
    if not df or df.read_only or df.fieldtype not in ("Date", "Float", "Int", "Currency", "Percent", "Data", "Small Text", "Text", "Select", "Link"):
        frappe.throw(_("The selected field cannot be changed automatically."))
    return df


def validate_change_items(change, capture=False):
    settings = get_project_cycle_settings()
    seen = set()
    for row in change.get("affected_items") or []:
        # Narrative/non-field items do not claim to be automatic field changes.
        if not row.get("field_name"):
            continue
        target = _target(change, row)
        df = _field(target, row, settings)
        key = (target.doctype, target.name, df.fieldname)
        if key in seen:
            frappe.throw(_("A field may appear only once in a Change Request."))
        seen.add(key)
        _typed_value(df, row.get("proposed_value"))
        if capture:
            current = target.get(df.fieldname)
            row.current_approved_value = "" if current is None else str(current)


def apply_change_request(doc):
    """Called in the native submit transaction; never commits independently."""
    settings = get_project_cycle_settings()
    if not settings.enable_automatic_change_application:
        frappe.throw(_("Automatic Change Application is disabled in Projects Settings."))
    if int(doc.docstatus) != 1 or doc.status != "Approved":
        frappe.throw(_("Submit the Change Request before implementing it."))
    if doc.change_applied:
        return
    rows = doc.get("affected_items") or []
    if not rows or any(not row.get("field_name") for row in rows):
        frappe.throw(_("Automatic execution requires an explicit field on every affected item."))
    # Stable ordering and row locks prevent concurrent change requests from
    # overwriting an approval snapshot. Save once per document.
    frappe.db.get_value("Project", doc.project, "name", for_update=True)
    groups = {}
    for row in rows:
        groups.setdefault((row.reference_doctype, row.reference_document), []).append(row)
    for (doctype, name), group in sorted(groups.items()):
        frappe.db.get_value(doctype, name, "name", for_update=True)
        target = _target(doc, group[0])
        target.check_permission("write")
        if int(target.docstatus) != 0:
            frappe.throw(_("Only editable records can be changed automatically; use the native amendment procedure instead."))
        for row in group:
            df = _field(target, row, settings)
            if not _matches(df, target.get(df.fieldname), row.get("current_approved_value")):
                frappe.throw(_("The affected field changed since approval. Review the request again."))
            target.set(df.fieldname, _typed_value(df, row.get("proposed_value")))
        target.save()  # Native permissions and validation; no bypass.
        for row in group:
            row.db_set("implementation_status", "Implemented")
    doc.db_set({"change_applied": 1, "status": "Implemented", "implementation_status": "Implemented",
                "actual_implementation_date": nowdate()})


@frappe.whitelist(methods=["POST"])
def confirm_manual_implementation(name, evidence):
    """Record a verified manual implementation; does not mutate target records."""
    doc = frappe.get_doc("Project Change Request", name)
    doc.check_permission("write")
    if not frappe.has_permission("Project Change Request", "submit", doc=doc):
        frappe.throw(_("Only a user authorized to submit Change Requests may confirm implementation."), frappe.PermissionError)
    frappe.db.get_value(doc.doctype, name, "name", for_update=True)
    doc.reload()
    doc.check_permission("write")
    if int(doc.docstatus) != 1 or doc.status not in ("Approved", "Implemented"):
        frappe.throw(_("Submit the Change Request before confirming implementation."))
    if doc.change_applied:
        return doc.name
    if not str(evidence or "").strip():
        frappe.throw(_("Record implementation evidence or a verifiable reference."))
    from qorg.qorg.finance_budget_grants.budget_transfers import is_budget_transfer, apply_approved_budget_transfer
    if is_budget_transfer(doc):
        apply_approved_budget_transfer(doc)
    settings = get_project_cycle_settings()
    for row in doc.get("affected_items") or []:
        if row.get("field_name"):
            target = _target(doc, row)
            df = _field(target, row, settings)
            if not _matches(df, target.get(df.fieldname), row.get("proposed_value")):
                frappe.throw(_("The proposed field value has not been implemented."))
        row.db_set("implementation_status", "Implemented")
    doc.db_set({"change_applied": 1, "status": "Implemented", "implementation_status": "Implemented",
                "actual_implementation_date": nowdate(), "implementation_notes": str(evidence).strip()})
    from qorg.qorg.project_management.services.project_reconciliation import reconcile_document_projects
    reconcile_document_projects(doc)
    return doc.name
