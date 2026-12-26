import frappe
from frappe import _
from frappe.utils import flt, now_datetime
from .settings import get_settings
from qorg.qorg.enterprise_foundation.feature_gates import company_gate_enabled

EDITABLE = {"qorg_activity_status", "qorg_completion_percent", "qorg_completion_remarks", "qorg_evidence_attachment"}
SYSTEM_FIELDS = {"modified", "modified_by", "creation", "owner", "docstatus", "parent", "parenttype", "parentfield"}
VERIFICATION_FIELDS = {"qorg_verified_by", "qorg_verified_on", "qorg_verification_remarks"}


def _rows(doc):
    return doc.get("activities") or doc.get("boarding_activities") or []


def validate_onboarding(doc, method=None):
    if not company_gate_enabled(doc, "enable_extended_employee_lifecycle"):
        return
    s = get_settings()
    old = doc.get_doc_before_save()
    hr = frappe.session.user == "Administrator" or "HR Manager" in frappe.get_roles()
    oldmap = {r.name: r for r in _rows(old)} if old else {}
    rows = _rows(doc)
    if old and not hr:
        if [r.name for r in rows] != [r.name for r in _rows(old)]:
            frappe.throw(_("Only HR may add, remove or reorder onboarding activities."), frappe.PermissionError)
        for row in rows:
            prev = oldmap[row.name]
            changed = {f for f in row.as_dict() if row.get(f) != prev.get(f) and f not in SYSTEM_FIELDS and not f.startswith("_")}
            assigned = (prev.get("qorg_assigned_user") or prev.get("user")) == frappe.session.user
            if changed and not assigned:
                frappe.throw(_("You may update only onboarding activities assigned to you."), frappe.PermissionError)
            if changed - EDITABLE:
                frappe.throw(_("Assigned users may update only status, completion, remarks, and evidence."), frappe.PermissionError)
            if assigned and prev.get("qorg_activity_status") == "Completed" and changed & EDITABLE and not s.allow_assigned_user_reopen:
                frappe.throw(_("Only HR may reopen a completed onboarding activity."), frappe.PermissionError)

    total = 0
    mandatory_open = []
    for row in rows:
        prev = oldmap.get(row.name)
        pct = min(max(flt(row.get("qorg_completion_percent")), 0), 100)
        row.qorg_completion_percent = pct
        if s.require_mandatory_activity_evidence and row.get("qorg_is_mandatory"):
            row.qorg_requires_evidence = 1
        changed_evidence = bool(prev and any(row.get(f) != prev.get(f) for f in ("qorg_completion_percent", "qorg_completion_remarks", "qorg_evidence_attachment")))
        verifying = bool(row.get("qorg_verified_by") and (not prev or row.get("qorg_verified_by") != prev.get("qorg_verified_by") or row.get("qorg_verified_on") != prev.get("qorg_verified_on")))
        if verifying and not hr:
            frappe.throw(_("Only HR can verify an onboarding activity."), frappe.PermissionError)
        if pct < 100 or changed_evidence:
            # A revision invalidates the prior verification.
            row.qorg_verified_by = None
            row.qorg_verified_on = None
            row.qorg_completed_by = None
            row.qorg_completed_on = None
        if pct >= 100:
            if row.get("qorg_requires_evidence") and not row.get("qorg_evidence_attachment"):
                frappe.throw(_("Evidence is required for completed activity: {0}").format(row.get("activity_name") or row.get("activity") or row.idx))
            if not prev or not prev.get("qorg_completed_on") or changed_evidence:
                row.qorg_completed_on = now_datetime()
                row.qorg_completed_by = frappe.session.user
            else:
                row.qorg_completed_on = prev.get("qorg_completed_on")
                row.qorg_completed_by = prev.get("qorg_completed_by")
            # HR enters their own user in Verified By; timestamp is server-controlled.
            if verifying and not changed_evidence:
                row.qorg_verified_by = frappe.session.user
                row.qorg_verified_on = now_datetime()
            if s.require_activity_verification and not row.get("qorg_verified_by"):
                row.qorg_activity_status = "Submitted for Verification"
                total += 100
            else:
                row.qorg_activity_status = "Completed"
                total += 100
        else:
            if row.get("qorg_activity_status") in ("Completed", "Submitted for Verification"):
                row.qorg_activity_status = "In Progress" if pct else "Not Started"
            total += pct
        if row.get("qorg_is_mandatory") and row.get("qorg_activity_status") != "Completed":
            mandatory_open.append(row.get("activity_name") or row.get("activity") or str(row.idx))
    if doc.meta.has_field("qorg_completion_percent"):
        completion = flt(total / len(rows), 2) if rows else 0
        if any(r.get("qorg_activity_status") != "Completed" for r in rows):
            completion = min(completion, 99.99)
        doc.qorg_completion_percent = completion
    # Native checklist completion is separate from QOrg service readiness.
    # Required activities awaiting verification never yield 100% readiness.
