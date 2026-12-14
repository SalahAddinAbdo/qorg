"""Consolidated, read-only staging acceptance report for the Experience Platform."""
from __future__ import annotations
import frappe
from frappe.utils import now_datetime
from qorg.run_experience_preflight import run as run_preflight
from qorg.qorg.experience.final_audit import run as run_final_audit
from qorg.qorg.experience.metadata_audit import run as run_metadata_audit
from qorg.qorg.experience.navigation_governance import run as run_navigation
from qorg.qorg.experience.profile_governance import build_preview
from qorg.qorg.experience.generic_journeys import get_generic_journey_registry

CHECK_NAMES = ("preflight", "metadata", "final_audit", "navigation", "profile_preview", "journeys")

def _capture(name, callback):
    try:
        result = callback() or {}
        return {"name": name, "ok": bool(result.get("ok", result.get("valid", True))), "result": result, "error": None}
    except Exception as exc:
        frappe.log_error(frappe.get_traceback(), f"Experience staging acceptance: {name}")
        return {"name": name, "ok": False, "result": None, "error": f"{type(exc).__name__}: {exc}"}

def build_report(company=None, device_class="Desktop"):
    checks = [
        _capture("preflight", run_preflight),
        _capture("metadata", run_metadata_audit),
        _capture("final_audit", run_final_audit),
        _capture("navigation", lambda: run_navigation(company=company, device_class=device_class)),
        _capture("profile_preview", lambda: build_preview(company=company, user=frappe.session.user, device_class=device_class)),
        _capture("journeys", get_generic_journey_registry),
    ]
    failed = [row["name"] for row in checks if not row["ok"]]
    return {
        "contract_version": "experience-staging-acceptance-v1",
        "generated_at": now_datetime(),
        "site": frappe.local.site,
        "company": company,
        "device_class": device_class,
        "checks": checks,
        "failed_checks": failed,
        "ok": not failed,
        "classification": "DIAGNOSTICS_PASSED_MANUAL_GATES_PENDING" if not failed else "STAGING_BLOCKED",
        "staging_accepted": False,
        "manual_gates_completed": False,
        "production_accepted": False,
        "manual_gates": ["desktop/mobile visual review", "RTL/LTR", "browser console", "role/company isolation", "journey drill-down accuracy", "print/PDF", "performance baseline"],
    }

@frappe.whitelist()
def run(company=None, device_class="Desktop"):
    frappe.only_for("System Manager")
    return build_report(company=company, device_class=device_class)
