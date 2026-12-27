from __future__ import annotations
import frappe
from frappe import _
from frappe.utils import flt
from qorg.qorg.project_management.settings import get_project_cycle_settings

def achievement(actual, target, direction="Higher is Better", settings=None):
    settings=settings or get_project_cycle_settings()
    actual=flt(actual); target=flt(target)
    if not target:
        return 100.0 if actual and direction=="Lower is Better" else 0.0
    value=(target/actual*100) if direction=="Lower is Better" and actual else (actual/target*100)
    return max(0.0, value if settings.allow_progress_above_100 else min(value, flt(settings.maximum_displayed_achievement or 100)))

def validate_progress_update(doc):
    settings=get_project_cycle_settings()
    seen_activities=set(); seen_indicators=set()
    for row in doc.get("activity_progress_entries") or []:
        if row.activity in seen_activities: frappe.throw(_("Activity {0} is duplicated.").format(frappe.bold(row.activity)))
        seen_activities.add(row.activity)
        project=frappe.db.get_value("Project Workplan Activity",row.activity,"project")
        if project != doc.project: frappe.throw(_("Activity {0} does not belong to this Project.").format(frappe.bold(row.activity)))
        maximum=flt(settings.maximum_displayed_achievement or 100)
        row.progress_percentage=max(0, flt(row.progress_percentage) if settings.allow_progress_above_100 else min(flt(row.progress_percentage),maximum))
        if settings.require_evidence_for_progress_updates and not (row.get("evidence") or row.get("evidence_reference")): frappe.throw(_("Evidence is required for Activity {0}.").format(frappe.bold(row.activity)))
    for row in doc.get("indicator_result_entries") or []:
        if row.indicator in seen_indicators: frappe.throw(_("Indicator {0} is duplicated.").format(frappe.bold(row.indicator)))
        seen_indicators.add(row.indicator)
        values=frappe.db.get_value("Project Indicator",row.indicator,["project","improvement_direction"],as_dict=True)
        if not values or values.project != doc.project: frappe.throw(_("Indicator {0} does not belong to this Project.").format(frappe.bold(row.indicator)))
        row.achievement_percentage=achievement(row.cumulative_actual,row.cumulative_target,values.improvement_direction,settings)
        if settings.require_verified_indicator_results and row.data_quality_status != "Verified": frappe.throw(_("Indicator {0} must be Verified.").format(frappe.bold(row.indicator)))

def apply_approved_update(doc):
    """Compatibility entrypoint: only reconciliation writes derived summaries."""
    if doc.status == "Approved":
        from qorg.qorg.project_management.services.project_reconciliation import reconcile_project
        return reconcile_project(doc.project)
